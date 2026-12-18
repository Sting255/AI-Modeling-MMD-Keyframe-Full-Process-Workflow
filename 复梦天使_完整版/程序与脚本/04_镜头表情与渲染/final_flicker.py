import csv
import subprocess
from collections import deque

import numpy as np
from scipy.ndimage import map_coordinates
from final_camera import BASE, OUT, COUNT, geometry


def boxes(camera):
    tilt = float(camera['tilt'])
    for upper, lower, head in geometry(np.load(BASE/'运镜版/全曲/motion.npz')):
        right, depth, height = np.moveaxis(np.concatenate([upper, lower], 1)-camera['eye'], -1, 0)
        forward = depth*np.cos(tilt)+height*np.sin(tilt)
        horizontal = right/forward
        vertical = (height*np.cos(tilt)-depth*np.sin(tilt))/forward
        padding = .21/forward.min(1)
        yield np.stack([horizontal.min(1)-padding, horizontal.max(1)+padding,
                        vertical.min(1)-padding, vertical.max(1)+padding], 1)


def scan(source, output):
    camera = np.load(OUT/'camera.npz')
    actors = np.stack(list(boxes(camera)), 1)
    frames = deque(maxlen=3)
    grid_y, grid_x = np.mgrid[2:1080:4, 2:1920:4]
    command = ['ffmpeg', '-v', 'error', '-i', source, '-an', '-pix_fmt', 'gray', '-f', 'rawvideo', '-']
    with subprocess.Popen(command, stdout=subprocess.PIPE) as movie, output.open('w', newline='', encoding='utf8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frame', 'samples', 'reversal_over_16', 'peak_block_mean', 'x', 'y'])
        for index, (lens, shift_x, shift_y) in enumerate(camera['path']):
            pixels = movie.stdout.read(1920*1080)
            gray = np.frombuffer(pixels, np.uint8).reshape(1080, 1920)
            focal = lens*1920/36
            center_x = 960-shift_x*1920
            center_y = 540+shift_y*1920
            if index in camera['cuts']:
                frames.clear()
                ray_x = (grid_x-center_x)/focal
                ray_y = (center_y-grid_y)/focal
            coord_x = center_x+ray_x*focal
            coord_y = center_y-ray_y*focal
            valid = (coord_x>2)&(coord_x<1918)&(coord_y>2)&(coord_y<900)
            for left, right, bottom, top in actors[index]:
                valid &= (ray_x<left)|(ray_x>right)|(ray_y<bottom)|(ray_y>top)
            sample = map_coordinates(gray, [coord_y-.5, coord_x-.5], order=1, output=np.int16)
            frames.append((sample, valid, center_x, center_y, focal))
            if len(frames)<3:
                continue
            before, current, after = frames
            mask = before[1]&current[1]&after[1]
            first = current[0]-before[0]
            last = current[0]-after[0]
            peak = np.where(mask & (np.sign(first)==np.sign(last)), np.minimum(abs(first), abs(last)), 0)
            blocks = peak.reshape(54, 5, 96, 5).mean((1, 3))
            row, column = np.unravel_index(blocks.argmax(), blocks.shape)
            point = (row*5+2, column*5+2)
            writer.writerow([index, mask.sum(), (peak>16).sum(), blocks.max(),
                             round(current[2]+ray_x[point]*current[4]), round(current[3]-ray_y[point]*current[4])])
        if movie.stdout.read() or movie.wait() or len(camera['path']) != COUNT:
            raise RuntimeError('帧数或解码异常')


if __name__ == '__main__':
    folder = OUT.parent/'交付'
    scan(next(folder.glob('01_*.mp4')), folder/'背景亮度.csv')
