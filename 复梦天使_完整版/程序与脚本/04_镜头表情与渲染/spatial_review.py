import argparse
import csv
import subprocess

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial.transform import Rotation
from spatial_camera import BASE, COUNT, HOME, TRACK, geometry


def frames(source):
    command = ['ffmpeg','-v','error','-i',source,'-an','-vf','scale=960:540:flags=area',
               '-pix_fmt','gray','-f','rawvideo','-']
    with subprocess.Popen(command,stdout=subprocess.PIPE) as process:
        while pixels := process.stdout.read(960*540):
            yield np.frombuffer(pixels,np.uint8).reshape(540,960)
        if process.wait():
            raise RuntimeError('解码失败')


def review(source, output, stride):
    track = np.load(TRACK)
    basis = Rotation.from_quat(track['rotation'][:,[1,2,3,0]]).as_matrix()
    focal = track['lens']*960/36
    eyes = track['eye']
    actors = geometry(np.load(BASE/'运镜版/全曲/motion.npz'))
    boxes = []
    for upper,lower,head in actors:
        local = np.einsum('nac,ncd->nad',np.concatenate([upper,lower],1)-eyes[:,None],basis)
        coords = local[:,:,:2]*focal[:,None,None]/np.maximum(.28,-local[:,:,2:])*[1,-1]+[480,270]
        padding = .23*focal/np.maximum(.28,-local[:,:,2].max(1))
        boxes.append(np.column_stack([coords.min(1)-padding[:,None],coords.max(1)+padding[:,None]]))
    grid_y,grid_x = np.mgrid[2:434:4,2:946:4]
    plane = np.array([0,5,0])
    def project(index):
        intrinsic = np.array([[focal[index],0,-480],[0,-focal[index],-270],[0,0,-1]])
        return intrinsic@basis[index].T@np.column_stack(([1,0,0],[0,0,1],plane-eyes[index]))
    transforms = np.stack([project(index) for index in range(COUNT)])
    def align(index, inverse, pixels):
        matrix = transforms[index]@inverse
        def row(axis):
            return matrix[axis,0]*grid_x+matrix[axis,1]*grid_y+matrix[axis,2]
        depth = row(2)
        coord_x, coord_y = row(0)/depth,row(1)/depth
        valid = (coord_x>1)&(coord_x<959)&(coord_y>1)&(coord_y<539)
        for actor in boxes:
            left,top,right,bottom = actor[index]
            valid &= (coord_x<left)|(coord_x>right)|(coord_y<top)|(coord_y>bottom)
        sample = map_coordinates(pixels,[coord_y-.5,coord_x-.5],order=1,output=np.int16)
        return sample,valid
    previous = None
    peaks = []
    boundaries = set(np.ceil(track['cuts']/stride).astype(int))
    with output.open('w',encoding='utf8',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame','samples','reversal_over_16','max_block','x','y','difference'])
        for number, pixels in enumerate(frames(source)):
            if number>=2 and number not in boundaries and number-1 not in boundaries:
                index = (number-1)*stride
                inverse = np.linalg.inv(transforms[index])
                before, current, after = [align(frame,inverse,image) for frame,image in
                    [(index-stride,previous),(index,middle),(index+stride,pixels)]]
                valid = before[1]&current[1]&after[1]
                first,last = current[0]-before[0],current[0]-after[0]
                peak = np.where(valid&(np.sign(first)==np.sign(last)),np.minimum(abs(first),abs(last)),0)
                blocks = peak.reshape(27,4,59,4).mean((1,3))
                row,column = np.unravel_index(blocks.argmax(),blocks.shape)
                difference = np.mean(abs(middle[::4,::4].astype(np.int16)-previous[::4,::4]))
                writer.writerow([index+1,valid.sum(),(peak>16).sum(),blocks.max(),column*32+16,
                                 row*32+16,round(difference,3)])
                peaks.append((float(blocks.max()),index+1))
            if number:
                previous = middle
            middle = pixels
    assert number+1 == (COUNT+stride-1)//stride
    print('Checked',len(peaks),'Peak blocks',sorted(peaks,reverse=True)[:8])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', action='store_true')
    if parser.parse_args().preview:
        review(HOME/'复审/全曲预览.mp4', HOME/'复审/亮度.csv',4)
    else:
        folder = HOME/'交付'
        review(next(folder.glob('01_*.mp4')),folder/'亮度.csv',1)
