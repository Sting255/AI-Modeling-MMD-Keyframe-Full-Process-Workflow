from pathlib import Path
import sys
import time

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
from capture_mhr import root, torch, cv2, np, build_sam3d_extractor, prepare_gpu_batch, _combine_batches


@torch.inference_mode()
def run():
    data = np.load(root/'pose'/'mhr70.npy')
    lookup = np.load(root/'制作'/'动作'/'dance_tracks.npz')['lookup']
    ordered = data[np.arange(len(data))[:,None],lookup]
    ordered[lookup<0] = np.nan
    source = next((root/'动作参考').glob('*.mp4'))
    video = cv2.VideoCapture(str(source))
    stride = round(video.get(cv2.CAP_PROP_FPS)/10)
    target = root/'pose'/'hands_sam3d.npz'
    device = torch.device('cuda:0')
    focal = np.hypot(1920,1080)
    camera = torch.tensor([[[focal,0,960],[0,focal,540],[0,0,1]]],device=device,dtype=torch.float32)
    estimator = build_sam3d_extractor(device,use_compile=False).estimator
    model = estimator.model
    result = np.full((len(data),3,2,21,3),np.nan,'f')
    pixels = np.full((*result.shape[:-1],2),np.nan,'f')
    first = 0
    if target.exists():
        with np.load(target) as saved:
            result, pixels, first = saved['points'],saved['pixels'],int(saved['count'])
    video.set(cv2.CAP_PROP_POS_FRAMES,first*stride)
    started = time.time()
    for start in range(first,len(data),3):
        stop = min(start+3,len(data))
        batch, indices = [], []
        for index in range(start,stop):
            ok,image = video.read()
            assert ok, index
            frame = torch.as_tensor(cv2.cvtColor(image,cv2.COLOR_BGR2RGB),device=device)
            for side, wrist in enumerate([62,41]):
                picture = frame.flip(1) if side==0 else frame
                for actor,body in enumerate(ordered[index]):
                    hand = body[wrist-20:wrist+1]
                    if not np.isfinite(hand).all():
                        continue
                    projected = hand[:,:2]/hand[:,2:]*focal+[960,540]
                    center = projected[[7,11,15,19,20]].mean(0)*.6 + (projected.max(0)+projected.min(0))*.2
                    size = np.clip(.255*focal/hand[-1,2],54,136)
                    if side==0:
                        center[0] = 1919-center[0]
                    box = np.r_[center-size/2,center+size/2].astype('f')[None]
                    batch.append(prepare_gpu_batch(picture,box,camera,estimator.transform_hand))
                    indices.append((index,actor,side))
            for skip in range(stride-1):
                video.grab()
        inputs = _combine_batches(batch,device)
        model._initialize_batch(inputs)
        hands = model.forward_step(inputs,decoder_type='hand')['mhr_hand']
        coords = hands['pred_keypoints_3d'][:,21:42].float().cpu().numpy()
        projected = hands['pred_keypoints_2d'][:,21:42].float().cpu().numpy()
        for key,points,screen in zip(indices,coords,projected):
            points = points-points[-1]
            if key[-1]==0:
                points[:,0] *= -1
                screen[:,0] = 1919-screen[:,0]
            result[key],pixels[key] = points,screen
        if start==first:
            print('first',result[first,0,0,::4],pixels[first,0,0,::4],flush=True)
        if start==first or stop%60==0 or stop==len(data):
            temp = target.with_suffix('.tmp.npz')
            np.savez(temp,points=result,pixels=pixels,count=stop)
            temp.replace(target)
            print(stop,len(data),round(time.time()-started,1),round(torch.cuda.max_memory_allocated()/1e9,2),flush=True)
    video.release()


if __name__=='__main__':
    run()
