import numpy as np

from native_cloth import _smooth, _unit, peak_excess
from soft_trial import tree


def fit(solver,coords,normals,bones,diagnose=False):
    panel = solver.cuffs[0]
    points = coords[panel.ids]
    rest = solver.cuff_rest[0]
    arm = solver.forearms[0].tree(coords)
    hands = [hand.tree(coords) for hand in solver.hands]
    other = solver.cuffs[1]
    hands.append(tree(other,coords[other.ids]))
    wrist = np.array(bones['手首.L'].head,'f')
    axis = _unit(wrist-np.array(bones['ひじ.L'].head,'f'))
    radial = points-wrist
    radial -= (radial@axis)[:,None]*axis
    direction = radial/np.maximum(.022,np.linalg.norm(radial,axis=1,keepdims=True))
    weight = _smooth((rest[:,0:1]-.345)/.135)
    initial = len(tree(panel,points).overlap(arm))
    max_strain = peak_excess(panel,points)+.0004
    best = points
    limit = initial
    options = []
    for slide in (.008,.016,.024,.032):
        for widen in (.002,.005,.009,.013):
            candidate = points+weight*(widen*direction-slide*axis)
            surface = tree(panel,candidate)
            count = len(surface.overlap(arm))
            hit = sum(len(surface.overlap(body)) for body in hands)
            strain = peak_excess(panel,candidate)
            options.append((count,hit,round(float(strain-max_strain)*1000,2),slide,widen))
            if not hit and count<limit and strain<=max_strain:
                limit,best = count,candidate
    if diagnose:
        print('fit',initial,limit,sorted(options)[:5],flush=True)
    if best is not points:
        panel.write(best,coords,normals)
