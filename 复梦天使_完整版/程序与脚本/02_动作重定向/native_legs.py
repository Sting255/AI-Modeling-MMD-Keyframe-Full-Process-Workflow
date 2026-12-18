"""60 Hz MHR70 to world-space MMD leg deltas, in unscaled rig metres."""

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, percentile_filter
from scipy.linalg import solveh_banded


def _smooth(values, sigma):
    return gaussian_filter1d(values, sigma, axis=0, mode="nearest")


def _length(values):
    return np.linalg.norm(values, axis=-1)


def _unit(values, fallback):
    norm = _length(values)[..., None]
    return np.where(norm > 1e-7, values / np.maximum(norm, 1e-7), fallback)


def _apply(matrix, vector):
    return np.einsum("...ij,...j->...i", matrix, vector)


def _ramp(values):
    weight = np.clip(values, 0, 1)
    return weight * weight * (3 - 2 * weight)


def _basis(axis, front):
    down = _unit(axis, [0, 0, -1])
    fallback = _unit(np.cross([0, 0, 1], down), [1, 0, 0])
    lateral = _unit(np.cross(front, down), fallback)
    return np.stack((lateral, np.cross(down, lateral), down), axis=-1)


def _pixel_rise(pixels, side, leg):
    feet = pixels[:, 17 + side * 3:20 + side * 3, 1]
    bottom = np.max(np.where(np.isfinite(feet), feet, -np.inf), axis=1)
    valid = np.isfinite(bottom)
    size = sum(_length(pixels[:, index + side] - pixels[:, index + side + 2])
               for index in (11, 13))
    sizes = size[np.isfinite(size) & (size > 20)]
    if valid.sum() < 3 or not sizes.size:
        return np.zeros(len(pixels))
    filled = np.interp(np.arange(len(bottom)), np.flatnonzero(valid), bottom[valid])
    filtered = _smooth(percentile_filter(filled, 50, size=3, mode="nearest"), 1.5)
    floor = percentile_filter(filtered, 90, size=45, mode="nearest")
    return np.clip((floor - filtered) * leg / np.median(sizes), 0, leg * .3) * valid


def _foot_rotation(points, side, pelvis, loaded):
    first = 15 + 3 * side
    big, small, heel = points[:, first:first + 3].transpose(1, 0, 2)
    direction = _smooth((big + small) * .5 - heel, 1.6)
    heading = _unit(-pelvis[:, :2, 1], [0, -1])
    flat = _length(direction[:, :2])
    confidence = _ramp((flat / np.maximum(_length(direction), 1e-6) - .29) / .57)
    forward = _unit(direction[:, :2], heading)
    similarity = (forward * heading).sum(1)
    confidence *= _ramp((similarity + .72) / .78)
    forward = heading + confidence[:, None] * (forward - heading)
    planar = _smooth(forward, 2.4)
    heading_angle = np.unwrap(np.arctan2(planar[:, 1], planar[:, 0]))
    heading_angle = _smooth(heading_angle, 2.1)
    turning = _smooth(_ramp((np.abs(np.gradient(heading_angle))-.07)/.10), 5.)
    heading_angle += turning * (_smooth(heading_angle, 5.)-heading_angle)
    forward = np.column_stack((np.cos(heading_angle), np.sin(heading_angle)))
    pitch = np.arctan2(direction[:, 2], _length(direction[:, :2]))
    bias = np.clip(np.median(pitch[loaded]), -.23, 0) if loaded.any() else 0
    pitch = np.clip(pitch - bias, -1.25, .85)
    lateral = (small - big) * (1 - 2 * side)
    roll = np.arctan2(lateral[:, 2], _length(lateral[:, :2]))
    roll = np.clip(_smooth(roll, 2), -.48, .48)
    flatten = _smooth(loaded.astype(float), 2)
    pitch = _smooth(pitch * (1 - .94 * flatten * _ramp((.34 - abs(pitch)) / .23)), 1.7)
    roll = _smooth(roll * .55 * (1 - .95 * flatten), 1.6)
    horizontal = np.column_stack((forward, np.zeros(len(points))))
    right = np.cross([0, 0, 1], horizontal)
    front = horizontal * np.cos(pitch[:, None])
    front[:, 2] = np.sin(pitch)
    up = np.cross(front, right)
    right = right * np.cos(roll[:, None]) + up * np.sin(roll[:, None])
    return np.stack((right, -front, np.cross(front, right)), axis=-1), pitch


def _plant(target, rotation, sole, support, leg, finishing=False):
    count = len(target)
    heights = rotation[:, 2] @ sole.T
    weights = np.exp(-(heights-heights.min(1, keepdims=True)) / (.004*leg))
    pivots = (weights @ sole) / weights.sum(1, keepdims=True)
    pivot = .5 * (pivots[:-1]+pivots[1:])
    step = np.diff(target[:, :2], axis=0) + _apply(np.diff(rotation, axis=0), pivot)[:, :2]
    strength = 42.
    if finishing:
        ground = target[:, 2, None] + heights
        shared = np.maximum(ground[1:], ground[:-1])
        pressure = np.exp(-np.maximum(shared-shared.min(1, keepdims=True), 0)/.0025)
        pivot = (pressure @ sole) / pressure.sum(1, keepdims=True)
        step = np.diff(target[:, :2], axis=0) + _apply(np.diff(rotation, axis=0), pivot)[:, :2]
        rate = 850 * _ramp((.017-shared.min(1))/.009)**2
        strength = 16.
    else:
        rate = 3400 * np.minimum(support[:-1], support[1:])**3
    desired = np.zeros((count, 2))
    desired[:-1] += step * rate[:, None]
    desired[1:] -= step * rate[:, None]
    system = np.zeros((3, count))
    system[0] = 1.
    system[0, :-1] += rate
    system[0, 1:] += rate
    system[1, :-1] = -rate
    system[0, :-2] += strength
    system[0, 1:-1] += 4 * strength
    system[0, 2:] += strength
    system[1, :-2] -= 2 * strength
    system[1, 1:-1] -= 2 * strength
    system[2, :-2] = strength
    shift = solveh_banded(system, desired, lower=True)
    size = _length(shift) / leg
    limit = .135 if finishing else .25
    gain = 1 / (1 + (size/limit)**8)**(1/8)
    target[:, :2] += shift * gain[:, None]


def _balance(solved, jump, leg):
    count = len(jump)
    rate = np.zeros(count-1)
    drift = np.zeros((count-1, 2))
    speeds = []
    for entry in solved:
        target, contour, rotation, pitch, floor, height, rise = entry[6:]
        displacement = np.diff(target[:, :2], axis=0)
        speed = _length(_smooth(np.gradient(target[:, :2], axis=0), 2.))
        speeds.append(speed)
        elevation = np.maximum(height, rise * .72)
        support = _ramp((.075 * leg - elevation) / (.06 * leg))
        stationary = 1 / (1 + (speed / (.021 * leg))**4)
        weight = support * stationary * (1 - _ramp(jump / (.05 * leg)))
        weight = np.minimum(weight[1:], weight[:-1]) * 78
        rate += weight
        drift += weight[:, None] * displacement
    diagonal = np.ones(count)
    diagonal[1:] += rate
    diagonal[:-1] += rate
    system = np.stack([diagonal, np.r_[-rate, 0.]])
    rhs = np.zeros((count, 2))
    rhs[1:] -= drift
    rhs[:-1] += drift
    shift = _smooth(solveh_banded(system, rhs, lower=True), 2.)
    return shift, speeds


def _support_drift(solved, leg):
    count = len(solved[0][6])
    rate = np.zeros(count-1)
    steps = np.zeros((count-1, 2))
    for entry in solved:
        target, contour, rotation = entry[6:9]
        ground = target[:, 2, None] + rotation[:, 2] @ contour.T
        heights = np.maximum(ground[:-1], ground[1:])
        weights = np.exp(-np.maximum(heights, 0) / (.004*leg))
        pivot = weights @ contour / weights.sum(1, keepdims=True).clip(1e-9)
        velocity = np.diff(target[:, :2], axis=0) + _apply(np.diff(rotation, axis=0), pivot)[:, :2]
        strength = 90 * _ramp((.019*leg-heights.min(1))/(.014*leg))
        rate += strength
        steps += velocity * strength[:, None]
    diagonal = np.ones(count)
    diagonal[1:] += rate
    diagonal[:-1] += rate
    system = np.stack([diagonal, np.r_[-rate, 0.]])
    rhs = np.zeros((count, 2))
    rhs[1:] -= steps
    rhs[:-1] += steps
    drift = _smooth(solveh_banded(system, rhs, lower=True), 1.25)
    return drift / (1 + (_length(drift)[:, None]/(.065*leg))**4)**.25


def _flight(hips, shift, limit, frames, actor, scale):
    start, stop = ((1897, 1920), (1850, 1874), (1880, 1904))[actor]
    if frames[0] > start-8 or frames[-1] < stop+8:
        return shift
    height = (hips[:, 2]+shift)*scale
    first, last = height[np.array([start, stop])-frames[0]]
    phase = (frames-start)/(stop-start)
    arc = first+(last-first)*phase + 4.905*(frames-start)*(stop-frames)/3600
    weight = _ramp((np.minimum(frames-start, stop-frames)+6)/6)
    path = height+weight*(arc-height)
    path += _ramp((np.minimum(frames-start, stop-frames)+8)/5)*(_smooth(path, 1.65)-path)
    return np.minimum(shift+(path-height)/scale, limit)


def _segment(rest, points, pixels, hips, pelvis, sole, frames, actor, scale):
    legs = []
    for side, suffix in enumerate((".L", ".R")):
        thigh, knee, ankle = (rest[name + suffix] for name in ("足", "ひざ", "足首"))
        upper, lower = knee - thigh, ankle - knee
        first, second = _length(upper), _length(lower)
        leg = first + second
        origin = hips + _apply(pelvis, thigh - rest["下半身"])
        top, mid, end = points[:, 9 + side:15 + side:2].transpose(1, 0, 2)
        down = _unit(_smooth(mid - top, 1.1), [0, 0, -1])
        shin = _unit(_smooth(end - mid, 1.1), down)
        target = origin + down * first + shin * second
        contour = sole * [1 - 2 * side, 1, 1] - ankle
        rise = _pixel_rise(pixels, side, leg)
        legs.append((suffix, upper, lower, origin, down, shin, target, contour, rise))

    low = np.minimum(*(entry[6][:, 2] + entry[7][:, 2].min() for entry in legs))
    baseline = _smooth(percentile_filter(low, 30, size=55, mode="nearest"), 9)
    baseline = np.clip(baseline, -.22 * leg, .22 * leg)
    solved = []
    for side, (suffix, upper, lower, origin, down, shin, target, contour, rise) in enumerate(legs):
        loaded = (target[:, 2] + contour[:, 2].min() < baseline + .055 * leg) & (rise < .048 * leg)
        rotation, pitch = _foot_rotation(points, side, pelvis, loaded)
        floor = -(rotation[:, 2] @ contour.T).min(axis=1)
        height = target[:, 2] - floor - baseline
        solved.append((suffix, upper, lower, origin, down, shin, target, contour,
                       rotation, pitch, floor, height, rise))

    lowest = np.minimum(solved[0][-2], solved[1][-2])
    common_rise = np.minimum(solved[0][-1], solved[1][-1])
    jump = np.maximum(lowest, common_rise * .82)
    jump = _smooth(np.maximum(jump, 0) * _ramp((jump / leg - .016) / .045), 1.3)
    translation, speeds = _balance(solved, jump, leg)
    hips = hips.copy()
    hips[:, :2] += translation
    corrections, weights = [], []
    predicted = [entry[6][:, :2] + translation for entry in solved]
    for side, (suffix, upper, lower, origin, down, shin, target, contour, rotation, pitch, floor, height, rise) in enumerate(solved):
        origin[:, :2] += translation
        target[:, :2] += translation
        first, second = _length(upper), _length(lower)
        leg = first + second
        relative = np.maximum(height - lowest, 0)
        lift = jump + np.maximum(relative, .55 * np.maximum(rise - common_rise, 0))
        stride = _ramp((speeds[side] - speeds[1-side] - .009*leg)/(.028*leg))
        swing = _smooth(stride * _ramp((speeds[side]/leg - .013)/.023), 2.3)
        travelling = _smooth(_ramp((speeds[side]/leg - .019)/.024) *
                             _ramp((speeds[side]-speeds[1-side])/(.011*leg)), 2.)
        lift = np.maximum(lift, .073 * leg * np.maximum(swing, travelling))
        support = _smooth(_ramp((.076 - lift / leg) / .06), 1.25)
        desired = floor + _smooth(lift * (1 - support), 1.35)
        contact = _ramp((.03*leg - (desired-floor)) / (.024*leg))
        _plant(target, rotation, contour, np.maximum(support, contact), leg)
        initial = target[:, :2].copy()
        _plant(target, rotation, contour, contact, leg)
        target[:, :2] = initial + .53 * _smooth(target[:, :2]-initial, 1.8)
        target[:, :2] = _smooth(target[:, :2], 1.35)
        corrections.append(desired - target[:, 2])
        weights.append((support + .08) * np.exp(-relative / (.07 * leg)))
        target[:, 2] = desired
        _plant(target, rotation, contour, contact, leg, finishing=True)

    adjustment = np.stack([entry[6][:,:2]-predicted[index] for index, entry in enumerate(solved)])
    horizontal_shift = _smooth(np.average(adjustment, axis=0, weights=np.stack(weights)[:,:,None].repeat(2, 2)), 4.)
    hips[:, :2] += .74*horizontal_shift
    limits = []
    for entry in solved:
        suffix, upper, lower, origin, down, shin, target = entry[:7]
        origin[:, :2] += .74*horizontal_shift
        anchored = target.copy()
        _plant(anchored, entry[8], entry[7], None, leg, finishing=True)
        target[:, :2] += .85 * _smooth(anchored[:, :2]-target[:, :2], 1.15)
        horizontal = _length(target[:, :2] - origin[:, :2])
        reach = np.sqrt(np.maximum((leg * .994) ** 2 - horizontal ** 2, 0))
        limits.append(target[:, 2] + reach - origin[:, 2])
    shift = np.average(np.stack(corrections), axis=0, weights=np.stack(weights))
    shift = .74 * _smooth(shift, 2.2) + .26 * _smooth(shift, 6)
    limit = np.maximum(np.minimum(*limits), shift - .17 * leg)
    envelope = percentile_filter(np.minimum(shift, limit), 0, size=5, mode="nearest")
    shift = np.minimum(_smooth(envelope, 2.1), limit)
    shift = _flight(hips, shift, limit, frames, actor, scale)
    adjusted = hips.copy()
    adjusted[:, 2] += shift
    result = {}
    for suffix, upper, lower, origin, down, shin, target, contour, rotation, pitch, floor, height, rise in solved:
        origin[:, 2] += shift
        first, second = _length(upper), _length(lower)
        vertical = target[:, 2] - origin[:, 2]
        radius = np.sqrt(np.maximum(((first + second) * .995)**2 - vertical**2, 0))
        offset = target[:, :2] - origin[:, :2]
        extent = _length(offset)
        excess = np.maximum(extent - radius, 0.)
        reduction = _smooth(percentile_filter(excess, 100, size=5, mode="nearest"), 1.65)
        target[:, :2] -= _unit(offset, [0., 0.]) * np.minimum(extent, np.maximum(excess, reduction))[:, None]
        transfer = _ramp((30-np.abs(frames-8007))/18)
        if transfer.any():
            locked = target.copy()
            _plant(locked, rotation, contour, None, leg, finishing=True)
            delta = _smooth(locked[:, :2]-target[:, :2], 1.2)
            delta /= (1+(_length(delta)[:, None]/(.055*leg))**4)**.25
            reach = target[:, :2]+transfer[:, None]*delta-origin[:, :2]
            fitted = origin[:, :2]+reach*np.minimum(1., radius/_length(reach).clip(1e-8))[:, None]
            target[transfer > 0, :2] = fitted[transfer > 0]
        axis = _unit(target - origin, down)
        distance = np.clip(_length(target - origin), abs(first - second) + 1e-5,
                           (first + second) * .9999)
        along = (distance ** 2 + first ** 2 - second ** 2) / (2 * distance)
        bend = np.sqrt(np.maximum(first ** 2 - along ** 2, 0))
        front = -.62 * rotation[:, :, 1] - .38 * pelvis[:, :, 1]
        pole = _smooth(down - shin + .17 * front, 1.8)
        guide = _unit(front - axis * (front * axis).sum(1, keepdims=True), front)
        alignment = (pole * guide).sum(1, keepdims=True)
        pole += guide * np.maximum(.22 - alignment, 0.)
        pole = _smooth(pole, 2.4)
        lateral = _basis(axis, pole)[:, :, 0]
        pole = np.cross(axis, lateral)
        femur = axis * along[:, None] + pole * bend[:, None]
        tibia = axis * distance[:, None] - femur
        rest_pole = upper / first - lower / second
        if _length(rest_pole) < 1e-5:
            rest_pole = np.array([0., -1., 0.])
        for name, bone, posed in (("足", upper, femur), ("ひざ", lower, tibia)):
            result[name + suffix] = _basis(posed, pole) @ _basis(bone, rest_pole).T
        result["足首" + suffix] = rotation
        result["つま先" + suffix] = rotation.copy()
    drift = _support_drift(solved, leg)
    adjusted[:, :2] += drift
    for entry in solved:
        entry[6][:, :2] += drift
    pivot = _ramp((72-np.abs(frames-9628))/34)
    final = pivot[:, None]*_support_drift(solved, leg)
    adjusted[:, :2] += final
    if actor == 1:
        for center in (5647, 9631, 10817):
            region = np.abs(frames-center)
            if region.min() > 6:
                continue
            velocity = np.zeros_like(final)
            for entry in solved:
                target, contour, rotation = entry[6:9]
                ground = (target[:, 2, None]+rotation[:, 2] @ contour.T)*scale
                contact = ground <= np.minimum(.008, ground.min(1, keepdims=True)+.005)
                patch = contact[:-1] & contact[1:]
                anchor = (patch @ contour)/patch.sum(1, keepdims=True).clip(1)
                speed = np.diff(target[:, :2]+final, axis=0)+_apply(np.diff(rotation, axis=0), anchor)[:, :2]
                velocity[1:] += .5*speed*patch.any(1)[:, None]
            velocity = _smooth(velocity, 1.35)
            correction = np.cumsum(velocity*_ramp((9-region)/6)[:, None], axis=0)
            correction -= correction[region.argmin()].copy()
            adjusted[:, :2] -= .52*correction*_ramp((38-region)/28)[:, None]
    return adjusted, result


def solve(rest, points, pixels, hips, pelvis, frames, actor, scale):
    """Return adjusted hips and eight global rest-relative rotation arrays."""
    path = Path(__file__).resolve().parents[1] / "制作" / "动作" / "dance_rig.json"
    rigs = json.loads(path.read_text(encoding="utf-8-sig"))
    sole = np.asarray(list(rigs.values())[actor]["sole"], dtype=float)
    frames = np.asarray(frames, dtype=np.int64)
    points, pixels, hips, pelvis = (np.asarray(array, dtype=float)
                                   for array in (points, pixels, hips, pelvis))
    segments = np.split(np.arange(len(frames)), np.flatnonzero(np.diff(frames) != 1) + 1)
    outputs = [_segment(rest, points[index], pixels[index], hips[index], pelvis[index], sole, frames[index], actor, scale)
               for index in segments]
    return (np.concatenate([output[0] for output in outputs]),
            {name: np.concatenate([output[1][name] for output in outputs])
             for name in outputs[0][1]})
