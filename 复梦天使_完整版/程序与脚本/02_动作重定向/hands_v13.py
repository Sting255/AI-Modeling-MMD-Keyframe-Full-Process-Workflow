"""Hand accents on the final local tracks, called after arms_v12.refine."""

from functools import lru_cache

import numpy as np
from scipy.spatial.transform import Rotation

from dance_solve import basis, blend, transform, transpose
from dance_track import FRAMES, blur, expand, fill, median, norm, unit
from dance_v2 import axis_angle, dot, reads
from dance_v4 import SIDES, window


@lru_cache(maxsize=1)
def _capture():
    tracks, points, valid, cues = reads()
    tracks.close()
    return points, valid, cues


def _local(performer, bone):
    rest = performer.bones[bone][:3, :3]
    values = performer.motion[performer.prefix+bone+'/q']
    return rest@Rotation.from_quat(values[:, [1, 2, 3, 0]]).as_matrix()@rest.T


def _write(performer, bone, matrix, active):
    rest = performer.bones[bone][:3, :3]
    key = performer.prefix+bone+'/q'
    original = performer.motion[key]
    values = Rotation.from_matrix(rest.T@matrix@rest).as_quat()[:, [3, 0, 1, 2]]
    values[dot(values, original) < 0] *= -1
    updated = original.copy()
    updated[active] = values[active]
    performer.motion[key] = updated


def _wrist(performer, side):
    chain = ['上半身', '上半身1', '上半身2', '肩'+side, '腕'+side, 'ひじ'+side, '手首'+side]
    position = np.zeros((FRAMES, 3))
    world = np.eye(3)
    for parent, child in zip(chain, chain[1:]):
        world = world@_local(performer, parent)
        position += transform(world, performer.head(child)-performer.head(parent))
    return position, world@_local(performer, '手捩'+side)


def _tip(performer, side, digit, numbers):
    joints = [digit+'指'+number+side for number in numbers]
    offsets = np.diff([performer.head(bone) for bone in joints], axis=0)
    position = performer.head(joints[0])-performer.head('手首'+side)
    world = np.eye(3)
    for bone, offset in zip(joints, [*offsets, .81*offsets[-1]]):
        world = world@_local(performer, bone)
        position = position+transform(world, offset)
    return position


def _steer(current, target, weight, maximum):
    delta = Rotation.from_matrix(transpose(current)@target).as_rotvec()
    delta *= np.minimum(1, maximum/np.maximum(norm(delta), 1e-8))[:, None]
    return current@Rotation.from_rotvec(blur(delta*weight[:, None], 1.55)).as_matrix()


def _join(performer, crown):
    wrists = [_wrist(performer, side) for side in SIDES]
    separation = blur(wrists[1][0]-wrists[0][0], 1.4)
    across = unit(separation)
    up = basis(across, [0, 0, 1])[:, :, 1]
    for index, (side, (_, parent)) in enumerate(zip(SIDES, wrists)):
        inward = (1-2*index)*across
        finger = _tip(performer, side, '人', '１２３')
        local = _local(performer, '手首'+side)
        world = parent@local
        angle = blur(np.arccos((norm(separation)/(2*norm(finger))).clip(.8, 1)), 1.5)
        direction = inward*np.cos(angle[:, None])+up*np.sin(angle[:, None])
        radial = performer.head('人指１'+side)-performer.head('小指１'+side)
        target = basis(direction, [0, 1, -.38])@transpose(basis(finger, radial))
        world = _steer(world, target, crown, 1.18)
        _write(performer, '手首'+side, transpose(parent)@world, crown > 0)


def refine(performer, index, side):
    """Refine one hand in place. Resolve paired tips once both arms are final."""
    points, valid, cues = _capture()
    samples = points[:, performer.actor, index]
    good = valid[:, performer.actor, index] & np.isfinite(samples).all((1, 2))
    front = samples[:, 11]-samples[:, 20]
    radial = samples[:, 7]-samples[:, 19]
    good &= (norm(front) > .035) & (norm(np.cross(front, radial)) > .001)
    measured = basis(front, radial)
    confidence = expand(good.astype(float), 1.25)
    observed = basis(expand(fill(measured[:, :, 0], ~good), 1.6),
                     expand(fill(measured[:, :, 1], ~good), 1.6))
    masks = {name: np.zeros(FRAMES) for name in ('point', 'v', 'heart', 'open', 'fist')}
    for cue in cues:
        if cue['actor'] == performer.actor and cue['side'] == index and cue['gesture'] in masks:
            masks[cue['gesture']][cue['begin']-1:cue['end']] = 1
    point, victory, heart, opened, fist = [blur(mask, 1.55) for mask in masks.values()]
    crown = window(122.94, 124.34, .22)
    cheek = point*(window(42.87, 43.66, .21)+window(129.24, 130.12, .21))
    flower = window(58.77, 59.51, .23)+window(145.14, 145.86, .23)
    free = performer.free*(1-window(79.7, 80.8))*(1-window(22.7, 24.22))
    free *= (1-window(34, 36.8))*(1-window(183.17, 192))
    head = performer.head
    palm = basis(head('中指１'+side)-head('手首'+side), head('人指１'+side)-head('小指１'+side))
    sign = 1-2*index
    flex = -sign*palm[:, 1]
    _, parent = _wrist(performer, side)
    world = parent@_local(performer, '手首'+side)
    target = observed@palm.T
    error = Rotation.from_matrix(transpose(world)@target).magnitude()
    trust = confidence*np.clip((1.85-error)/.95, 0, 1)
    weight = (.12+.36*point+.32*victory+.21*opened+.25*flower)*trust*free
    world = _steer(world, target, weight, .75)
    inward = np.tile([-sign, .06, .06], (FRAMES, 1))
    target = basis(inward, [0, .52, 1])@palm.T
    world = _steer(world, target, .86*cheek*free, 1.16)
    _write(performer, '手首'+side, transpose(parent)@world, free > 0)

    for digit, name in enumerate('人中薬小'):
        base = 7+4*digit
        proximal = unit(samples[:, base-1]-samples[:, base])
        distal = unit(samples[:, base-3]-samples[:, base-2])
        bend = np.arccos(dot(proximal, distal).clip(-1, 1))
        curve = expand(median(fill(bend, ~good), 3), 1.12)
        spread = np.arctan2(dot(proximal, measured[:, :, 1]), dot(proximal, measured[:, :, 0]))
        fan = expand(fill(spread.clip(-.32, .32), ~good), 1.36)
        for segment, number in enumerate('１２３'):
            bone = name+'指'+number+side
            original = _local(performer, bone)
            local = Rotation.from_matrix(original).as_rotvec()
            amount = local@flex
            curl = (curve/2.28).clip(0, 1)
            desired = [.96, 1.47, .88][segment]*curl
            amount += .28*confidence*(desired-amount)
            splay = local@palm[:, 2]
            splay += .32*confidence*(fan-splay)
            for mask, closed, spacing in [
                (.64*opened, .024+.025*digit, [.20, .035, -.095, -.225][digit]),
                (.78*fist, .94, 0),
                (point, float(digit > 0), .025),
                (victory, float(digit > 1), [.36, -.23, -.03, -.06][digit]),
                (flower, .17+.033*digit, [.23, .07, -.08, -.24][digit]),
                (crown, .055+.012*digit, .018-.022*digit),
            ]:
                goal = [.026, .043, .022][segment]+closed*[1.08, 1.46, .89][segment]
                amount += mask*(goal-amount)
                splay += mask*(spacing-splay)
            target = axis_angle(flex, amount)
            if segment == 0:
                target = axis_angle(palm[:, 2], splay)@target
            result = blend(original, target, free)
            _write(performer, bone, result, free > 0)

    for segment, number in enumerate('０１２'):
        bone = '親指'+number+side
        result = _local(performer, bone)
        for mask, bends, fans in [
            (point*free, [-.21, -.08, .08], [.27, .23, .04]),
            (victory*free, [.52, .31, .44], [-.52, -.29, 0]),
            (crown*free, [.54, .23, .08], [.03, .09, .02]),
            (heart, [-.08+.035*index, .165-.02*index, .01], [.245, .325-.018*index, .025]),
        ]:
            pose = axis_angle(flex, np.full(FRAMES, bends[segment]))
            pose = pose@axis_angle(palm[:, 2], np.full(FRAMES, fans[segment]))
            result = blend(result, pose, mask)
        _write(performer, bone, result, ((point+victory+crown)*free+heart) > 0)

    if index == 1:
        _join(performer, crown*free)
