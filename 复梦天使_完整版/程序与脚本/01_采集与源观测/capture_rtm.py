import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import numpy as np
from dance_track import BASE, OUT, identities, fill, blur

sys.path.insert(0,str(BASE/'pose'/'rtm_lib'))
import cv2
import onnxruntime as ort


def capture():
    ort.set_default_logger_severity(3)
    with ZipFile(BASE/'pose'/'rtmpose-m.zip') as archive:
        model = archive.read(next(name for name in archive.namelist() if name.endswith('.onnx')))
    engine = ort.InferenceSession(model,providers=['DmlExecutionProvider','CPUExecutionProvider'])
    print(engine.get_providers(),flush=True)
    lookup,_ = identities()
    raw = json.loads((BASE/'pose'/'raw_all.json').read_text(encoding='utf8'))
    frames = raw['frames']
    boxes = np.zeros((len(frames),3,4))
    for index,frame in enumerate(frames):
        for actor,entry in enumerate(lookup[index]):
            if entry>=0:
                boxes[index,actor] = frame['people'][entry]['box']
    for actor in range(3):
        boxes[:,actor] = blur(fill(boxes[:,actor],lookup[:,actor]<0),.7)
    count = raw['frame_count_source']
    boxes = np.stack([np.interp(np.arange(count),np.arange(len(boxes))*6,track) for track in boxes.reshape(len(boxes),-1).T],axis=1).reshape(count,3,4)
    center = (boxes[:,:,:2]+boxes[:,:,2:])*.5
    scale = ((boxes[:,:,2:]-boxes[:,:,:2])/[192,256]).max(-1)*1.27
    offset = center-scale[:,:,None]*[96,128]
    reader = cv2.VideoCapture(str(next((BASE/'动作参考').glob('*35683241822.mp4'))))
    assert reader.isOpened()
    dest = OUT/'第六版'
    dest.mkdir(exist_ok=True)
    points = np.empty((count,3,17,3),np.float32)
    started = time.monotonic()
    for start in range(0,count,8):
        stop = min(start+8,count)
        patches = []
        for index in range(start,stop):
            valid,image = reader.read()
            assert valid,index
            for actor in range(3):
                size = scale[index,actor]
                left,top = offset[index,actor]
                affine = np.float32([[size,0,left],[0,size,top]])
                patches.append(cv2.warpAffine(image,affine,(192,256),flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR))
        batch = (np.float32(patches)[:,:,:,::-1]-np.float32([123.675,116.28,103.53]))/np.float32([58.395,57.12,57.375])
        across,down = engine.run(None,{engine.get_inputs()[0].name:np.ascontiguousarray(batch.transpose(0,3,1,2))})
        coords = np.stack([across.argmax(-1),down.argmax(-1)],axis=-1).reshape(-1,3,17,2)*.5
        points[start:stop,:,:,:2] = coords*scale[start:stop,:,None,None]+offset[start:stop,:,None]
        points[start:stop,:,:,2] = np.minimum(across.max(-1),down.max(-1)).reshape(-1,3,17)
        if start%800==0 or stop==count:
            print(stop,round(time.monotonic()-started,1),np.round(points[start,:,9],2),flush=True)
    reader.release()
    np.save(dest/'rtmpose60.npy',points)


if __name__=='__main__':
    capture()
