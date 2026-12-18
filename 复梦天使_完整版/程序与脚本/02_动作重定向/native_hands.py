"""Finger deltas in the model's rest-world basis, sampled at 60 Hz."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial.transform import Rotation

__all__ = ["solve"]

_ROOT = Path(__file__).resolve().parents[1] / "制作" / "动作"
_CAPTURE = _ROOT / "原片多源动捕"
_POSES = {
    "open":  (.08, .035, .045, .065, .09),
    "relax": (.32, .21, .26, .32, .38),
    "fist":  (.85, .91, .96, .98, .97),
    "point": (.62, .025, .89, .95, .96),
    "v":     (.69, .035, .055, .93, .96),
    "heart": (.09, .34, .39, .44, .49),
}


def _norm(vector):
    return np.linalg.norm(vector, axis=-1)


def _unit(vector):
    return vector / np.maximum(_norm(vector)[..., None], 1e-9)


def _dot(first, second):
    return np.sum(first * second, axis=-1)


def _clip(values):
    return np.clip(values, 0., 1.)


def _smooth(values, sigma):
    return gaussian_filter1d(values, sigma, axis=0, mode="nearest")


def _rotate(axis, degrees):
    return Rotation.from_rotvec(np.deg2rad(degrees)[:, None] * axis).as_matrix()


def _measure(joints, wrist, side, palm=None):
    bases = joints[:, :, 0]
    reach = bases - wrist[:, None]
    width = _norm(bases[:, 1] - bases[:, 4])
    forward = _unit(reach[:, 2])
    cross = np.cross(forward, bases[:, 1] - bases[:, 4])
    normal = (1 - 2 * side) * _unit(cross)
    if palm is not None:
        agreement = _clip((_dot(normal, palm) - .25) / .65)
        normal = _unit(normal + (.35 * agreement[:, None]) * palm)
    segments = np.diff(joints, axis=2)
    lengths = _norm(segments) / np.maximum(width[:, None, None], 1e-8)
    quality = _clip((lengths.min(2) - .045) / .12) * _clip((1.35 - lengths.max(2)) / .45)
    aspect = _norm(reach[:, 2]) / np.maximum(width, 1e-8)
    quality *= _clip((_norm(cross) / np.maximum(width, 1e-8) - .3) / .5)[:, None]
    quality *= (_clip((aspect - .45) / .45) * _clip((2.8 - aspect) / .8))[:, None]
    directions = _unit(segments)
    bend = np.rad2deg(np.arccos(np.clip(_dot(directions[:, :, 1:], directions[:, :, :-1]), -1, 1)))
    base = np.rad2deg(np.arctan2(_dot(directions[:, :, 0], normal[:, None]),
                                 _dot(directions[:, :, 0], forward[:, None])))
    flex = _clip(np.dstack((base, bend)) / [78., 98., 62.])
    opposition = _norm(joints[:, 0, 3] - bases[:, 4]) / np.maximum(width, 1e-8)
    thumb = .72 * _clip((1.55 - opposition) / .88) + .28 * flex[:, 0, 2]
    flex[:, 0] = thumb[:, None]
    quality *= np.isfinite(flex).all(2)
    return np.nan_to_num(flex), np.nan_to_num(quality)


@lru_cache(maxsize=1)
def _observations():
    with np.load(_CAPTURE / "rtmw133.npz") as whole, np.load(_CAPTURE / "observations60.npz") as fused:
        raw = whole["points"][:, :, 91:].reshape(-1, 3, 2, 21, 3)
        wrist = fused["xy"][:, :, 4:6]
        valid = whole["valid"][:, :, None] & (_norm(raw[..., 0, :2] - wrist) < 22)
        samples, accepted = fused["hand_frame"], fused["hands_ok"]
    with np.load(_CAPTURE / "mp_hands21.npz") as hands:
        if not np.array_equal(samples, hands["frame"]):
            raise ValueError("MediaPipe hand frame mismatch")
        return raw, valid, samples, accepted, hands["world"]


def _evidence(frames, actor, side):
    raw, valid, samples, accepted, world = _observations()
    inside = (frames >= 0) & (frames < len(raw))
    index = np.clip(frames, 0, len(raw) - 1)
    pixels = raw[index, actor, side].astype(float)
    distance = _norm(pixels[:, 1:, :2] - pixels[:, :1, :2]).reshape(-1, 5, 4)
    scale = distance[:, [1, 1, 2, 3, 4], 0]
    score = pixels[:, 1:, 2].reshape(-1, 5, 4).mean(2)
    weight = _clip((score - 2.85) / 1.8) * _clip((scale - 9) / 10) * _clip((47 - scale) / 12)
    weight *= (inside & valid[index, actor, side])[:, None]
    ratio = distance[:, :, 3] / np.maximum(scale, 1.)
    curl = _clip(([1.6, 1.92, 1.96, 1.91, 1.8] - ratio) / .96)
    curl[:, 0] = curl[:, 1:].mean(1) * .78 + .08
    weight[:, 0] *= .38
    weight = np.nan_to_num(weight * np.isfinite(curl))
    measured = np.zeros((len(frames), 5, 3))
    confidence = np.zeros_like(weight)
    keep = accepted[:, actor, side] & (samples >= frames[0]) & (samples <= frames[-1])
    if keep.any():
        local = world[keep, actor, side].astype(float)
        position = samples[keep] - frames[0]
        measured[position], confidence[position] = _measure(
            local[:, 1:].reshape(-1, 5, 4, 3), local[:, 0], side)
    return np.nan_to_num(curl), weight, measured, confidence


def _annotations(frames, actor, side):
    padded = np.arange(frames[0] - 14, frames[-1] + 15) // 2 + 1
    labels = np.zeros((len(padded), 7))
    for cue in json.loads((_ROOT / "hand_cues.json").read_text(encoding="utf-8-sig")):
        if (cue["actor"], cue["side"]) == (actor, side):
            gesture = cue["gesture"]
            selected = (padded >= cue["begin"]) & (padded <= cue["end"])
            labels[selected] = (*_POSES[gesture], 1., gesture == "v")
    return _smooth(labels, 3.25)[14:-14]


def _bridge(values, weight):
    result = np.empty_like(values)
    time = np.arange(len(values))
    for digit, neutral in enumerate(_POSES["relax"]):
        known = time[weight[:, digit] > .12]
        if not len(known):
            result[:, digit] = neutral
            continue
        right = np.searchsorted(known, time)
        before = known[np.maximum(right - 1, 0)]
        after = known[np.minimum(right, len(known) - 1)]
        gap = np.minimum(abs(time - before), abs(time - after))
        hold = np.exp(-np.maximum(gap - 9, 0) ** 2 / 900.)
        for joint in range(3):
            trace = np.interp(time, known, values[known, digit, joint])
            result[:, digit, joint] = neutral + (trace - neutral) * hold
    return result


def _pose(points, hand, frames, actor, side, normal):
    start = 42 - 21 * side
    joints = points[:, start:start + 20].reshape(-1, 5, 4, 3)[:, :, ::-1]
    sam, quality = _measure(joints, points[:, start + 20], side, hand @ normal)
    margin = 120
    context = np.arange(frames[0] - margin, frames[-1] + margin + 1)
    section = slice(margin, -margin)
    curl, visible, local, confidence = _evidence(context, actor, side)
    quality *= .25 + .75 * visible[section]
    confidence *= 1.4
    weight = visible * .68 + confidence
    weight[section] += quality
    total = (.68 * visible * curl)[..., None] + local * confidence[..., None]
    total[section] += sam * quality[..., None]
    flex = _bridge(total / np.maximum(weight[..., None], 1e-8), weight)
    flex = median_filter(flex, size=(5, 1, 1), mode="nearest")
    flex = _smooth(.56 * flex + .44 * flex.mean(2, keepdims=True), 2.6)[section]
    cues = _annotations(frames, actor, side)
    flex = flex * (1 - .94 * cues[:, 5, None, None]) + .94 * cues[:, :5, None]
    return flex, cues[:, 6]


def solve(rest, points, hand, frames, actor, side):
    """Return fifteen parent-relative finger rotations before rest-axis conversion."""
    suffix = (".L", ".R")[side]
    names = [[digit + "指" + number + suffix for number in ("０１２" if digit == "親" else "１２３")]
             for digit in "親人中薬小"]
    frames = np.asarray(frames, dtype=np.int64)
    if not len(frames):
        return {name: np.empty((0, 3, 3)) for chain in names for name in chain}
    heads = np.asarray([[rest[name] for name in chain] for chain in names], dtype=float)
    sign = 1 - 2 * side
    palm = heads[2, 0] - rest["手首" + suffix]
    forward = _unit(palm)
    normal = sign * _unit(np.cross(forward, heads[1, 0] - heads[4, 0]))
    flex, victory = _pose(np.asarray(points, float), np.asarray(hand, float), frames, actor, side, normal)
    result = {}
    thumb = flex[:, 0, 0]
    proportion = _norm(heads[1, 1] - heads[1, 0]) / max(_norm(palm), 1e-8)
    lift = (13 + 11 * _clip((proportion - .45) / .2)) * thumb
    result[names[0][0]] = (_rotate(np.cross(forward, normal), lift)
                           @ _rotate(sign * forward, 41 * thumb)
                           @ _rotate(sign * normal, 26 * thumb - 5))
    result[names[0][1]] = _rotate(sign * normal, -31 * thumb)
    result[names[0][2]] = _rotate(sign * normal, -46 * thumb)
    for digit in range(1, 5):
        direction = _unit(heads[digit, 1] - heads[digit, 0])
        hinge = _unit(np.cross(direction, normal))
        fan = (7., 1., -4., -10.)[digit - 1] * (1 - flex[:, digit].mean(1)) ** 2
        fan += (7., -9., 0., 0.)[digit - 1] * victory
        base, middle, tip = names[digit]
        result[base] = _rotate(sign * normal, fan) @ _rotate(hinge, 77 * flex[:, digit, 0])
        result[middle] = _rotate(hinge, 98 * flex[:, digit, 1])
        result[tip] = _rotate(hinge, 61 * (.6 * flex[:, digit, 2] + .4 * flex[:, digit, 1]))
    return result
