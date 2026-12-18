"""Local arm and hand pass for Concert, immediately after fingers()."""

import numpy as np
from scipy.spatial.transform import Rotation

from dance_track import blur, norm, unit
from dance_solve import basis, transpose
from dance_v4 import window
from dance_v10 import pulse


def _turn(axis, angle):
    return Rotation.from_rotvec(angle[:, None]*axis).as_matrix()


def _roll(matrix, axis):
    quat = Rotation.from_matrix(matrix).as_quat()
    along = quat[:, :3]@axis
    scalar = quat[:, 3]
    return np.arctan2(2*scalar*along, scalar**2-along**2)


def _digits(read, write, palm, sign, free, jump, small):
    flex = -sign*palm[:, 1]
    curls = []
    for finger in '人中薬小':
        middle = Rotation.from_matrix(read(finger+'指２')).as_rotvec()
        curls.append(middle@flex/1.54)
    closure = np.median(curls, axis=0).clip(0, 1)
    fist = jump*np.clip((blur(np.min(curls, axis=0), 1.3)-.55)/.32, 0, 1)
    opened = small*np.clip((.52-blur(closure, 1.3))/.29, 0, 1)
    for digit, finger in enumerate('人中薬小'):
        curl = blur(curls[digit], .85).clip(0, 1)
        curl += fist*([.86, .93, .96, .91][digit]-curl)
        curl += opened*([.035, .06, .10, .15][digit]-curl)
        for segment, number in enumerate('１２３'):
            bone = finger+'指'+number
            local = Rotation.from_matrix(read(bone)).as_rotvec()
            target = blur(local, .84)
            bend = target@flex
            wanted = [.025, .035, .018][segment]+curl*[1.17, 1.49, .89][segment]
            strength = .26+.62*(fist+opened)
            target += (strength*(wanted-bend))[:, None]*flex
            if segment == 0:
                fan = [.18, .035, -.08, -.19][digit]
                spread = opened*(fan-target@palm[:, 2])-fist*(target@palm[:, 2])*.76
                target += spread[:, None]*palm[:, 2]
            write(bone, Rotation.from_rotvec(local+free[:, None]*(target-local)).as_matrix())
    for number in '０１２':
        bone = '親指'+number
        local = Rotation.from_matrix(read(bone)).as_rotvec()
        target = blur(local, 1.02)
        if number == '２':
            bend = target@flex
            target += (.68*(fist*(.58-bend)+opened*(.12-bend)))[:, None]*flex
        write(bone, Rotation.from_rotvec(local+free[:, None]*(target-local)).as_matrix())


def refine(performer, index, side):
    """Edit final local quaternions in place without consulting cached world poses."""
    motion = performer.motion
    free = performer.free*(1-window(22.7, 24.22))*(1-window(79.7, 80.8))
    jump = pulse(performer.apex, .164)*performer.air
    small = pulse(performer.sync, .128)*performer.small

    def read(bone):
        rest = performer.bones[bone+side][:3, :3]
        values = motion[performer.prefix+bone+side+'/q']
        return rest@Rotation.from_quat(values[:, [1, 2, 3, 0]]).as_matrix()@rest.T

    def write(bone, matrix):
        rest = performer.bones[bone+side][:3, :3]
        key = performer.prefix+bone+side+'/q'
        original = motion[key]
        values = Rotation.from_matrix(rest.T@matrix@rest).as_quat()[:, [3, 0, 1, 2]]
        values[(values*original).sum(1) < 0] *= -1
        values[free == 0] = original[free == 0]
        motion[key] = values

    def head(bone):
        return performer.head(bone+side)

    upper = unit(head('ひじ')-head('腕'))
    fore = unit(head('手首')-head('ひじ'))
    palm = basis(head('中指１')-head('手首'), head('人指１')-head('小指１'))
    arm, elbow, twist, wrist = map(read, ('腕', 'ひじ', '手捩', '手首'))

    plane = basis(upper, [0, -1, 0])
    direction = elbow@fore@plane
    bank = np.arctan2(direction[:, 2], direction[:, 1].clip(.29))
    steps = Rotation.from_matrix(transpose(arm[:-1])@arm[1:]).as_rotvec()
    spin = np.r_[0, np.cumsum(steps@upper)]
    desired = spin+blur(.48*np.tanh(bank/.58), 1.45)
    adjust = _turn(upper, free*(blur(desired, 1.58)-spin))
    elbow = transpose(adjust)@elbow
    angle = np.arctan2(direction[:, 1], direction[:, 0])
    neutral = np.arctan2(fore@plane[:, 1], fore@upper)
    hinge = _turn(plane[:, 2], angle-neutral)
    residual = _roll(transpose(hinge)@elbow, fore)
    unwind = _turn(fore, -free*blur(.52*np.tanh(residual/.54), 1.55))
    write('腕', arm@adjust)
    write('ひじ', elbow@unwind)

    twist = transpose(unwind)@twist
    current = _roll(twist, fore)
    roll = blur(current+.52*np.tanh(_roll(wrist, fore)/.72), 1.96)
    bounded = roll.clip(-1.22, 1.22)
    bounded += .29*np.tanh((roll-bounded)/.29)
    transfer = _turn(fore, free*(bounded-current))
    write('手捩', twist@transfer)
    local = Rotation.from_matrix(transpose(transfer)@wrist).as_rotvec()@palm
    target = blur(local, 1.12)
    radius = norm(target[:, 1:]/[.88, .55])
    excess = np.maximum(radius-.74, 0)
    scale = (.74+.32*np.tanh(excess/.32))/np.maximum(radius, .74)
    target[:, 1:] *= (scale*(1-.42*jump-.27*small))[:, None]
    target[:, 0] *= .64
    write('手首', Rotation.from_rotvec((local+free[:, None]*(target-local))@palm.T).as_matrix())
    _digits(read, write, palm, 1-2*index, free, jump, small)
