from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial.transform import Rotation

from spatial_camera import BASE, COUNT, TRACK, geometry


def design(target):
    track = np.load(TRACK)
    actors = geometry(np.load(BASE/'运镜版/全曲/motion.npz'))
    heads = np.stack([actor[2] for actor in actors],1)
    points = np.concatenate([actor[0] for actor in actors],1)
    basis = Rotation.from_quat(track['rotation'][:,[1,2,3,0]]).as_matrix()
    poses = np.zeros((COUNT,4,4))
    track_eye = np.zeros((COUNT,3))
    shots = [(8072,1),(8114,None),(8599,1),(8864,None),(9046,0),(9086,2),
             (9126,None),(9746,2),(9946,0),(10102,1),(10302,None),(10696,None)]
    for (start,actor),stop in zip(shots,[row[0] for row in shots[1:]]+[COUNT]):
        span = slice(start,stop)
        axes = basis[span]
        right,up,back = axes.transpose(2,0,1)
        phase = np.linspace(0,1,stop-start)
        if actor is None:
            group = heads[span]
            center = (group.max(1)+group.min(1))*.5
            center[:,2] = 1.03
            center = gaussian_filter1d(center,19,axis=0)
            local = (group-center[:,None]) @ axes
            center += right*((local[:,:,0].max(1)+local[:,:,0].min(1))*.5)[:,None]
            center = gaussian_filter1d(center,16,axis=0)
            distance = np.linalg.norm(track['eye'][span]-center,axis=1)
            distance = np.maximum(4.4,distance*.76+1.65)
            eye = center+distance[:,None]*back
            projected = (group-eye[:,None]) @ axes
            extent = ((abs(projected[:,:,0])+.24)/-projected[:,:,2]).max(1)/.435
            hands = (points[span]-eye[:,None]) @ axes
            arm = (abs(hands[:,:,0])/-hands[:,:,2]).max(1)/.52
            field = gaussian_filter1d(maximum_filter1d(np.maximum(extent,arm),39),20)
            field = np.maximum(field,2.17/distance)
            if start==10302:
                field *= 1.15-.14*phase
            if start==10696:
                field *= 1+.07*phase
        else:
            center = gaussian_filter1d(heads[span,actor],7,axis=0)
            close = start in (8072,9046,9086)
            center[:,2] -= (.236 if close else .405)
            distance = (2.25 if close else 3.)+.22*phase
            eye = center+distance[:,None]*back
            field = ((.84 if close else 1.19)+.06*np.cos(np.pi*phase))/distance
        view = np.tile(np.eye(4),(len(phase),1,1))
        view[:,:3,:3] = axes.transpose(0,2,1)
        view[:,:3,3] = -np.einsum('nij,nj->ni',view[:,:3,:3],eye)
        projection = np.zeros_like(view)
        projection[:,0,0] = 2/field
        projection[:,1,1] = 2/field*9/16
        projection[:,2,2] = -(80+.28)/(80-.28)
        projection[:,2,3] = -2*80*.28/(80-.28)
        projection[:,3,2] = -1
        poses[span] = projection @ view
        track_eye[span] = eye
    assert np.isfinite(poses).all()
    np.savez(target,projection=poses[8072:].astype('f'),eye=track_eye[8072:].astype('f'),start=8073)


if __name__=='__main__':
    design(Path(sys.argv[1]))
