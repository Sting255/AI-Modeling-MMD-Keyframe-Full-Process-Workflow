from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '制作/原生60帧/最终交付/面部'
MASTER = ROOT / '制作/动作/第十版/复梦天使_中文版.wav'


def separate():
    sys.path.append(str(ROOT / 'pose/rtm_lib'))
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.enable_mem_pattern = False
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    providers = ['CPUExecutionProvider']
    if 'DmlExecutionProvider' in ort.get_available_providers():
        providers.insert(0, 'DmlExecutionProvider')
    model = ort.InferenceSession(str(OUT / 'UVR-MDX-NET-Voc_FT.onnx'), options, providers=providers)
    audio = subprocess.check_output(['ffmpeg','-v','error','-i',str(MASTER),'-ar','44100',
                                     '-ac','2','-f','f32le','-'])
    stereo = np.frombuffer(audio, '<f4').reshape(-1, 2).T
    size, hop = 7680, 1024
    window = signal.windows.hann(size, sym=False).astype('f')
    margin = 24
    stride = 255 - 2 * margin
    padded = np.pad(stereo, ((0,0),(margin*hop,256*hop)))
    chunks = []
    for start in range(0, stereo.shape[1], stride*hop):
        segment = padded[:, start:start+255*hop]
        spec = signal.stft(segment,nperseg=size,noverlap=size-hop,window=window)[2]
        bands = spec[:,:3072] * window.sum()
        tensor = np.stack([bands.real,bands.imag],axis=1).reshape(1,4,3072,256)
        result = model.run(None,{model.get_inputs()[0].name:tensor})[0][0]
        spec.fill(0)
        spec[:,:3072] = (result[::2]+1j*result[1::2])/window.sum()
        voice = signal.istft(spec,nperseg=size,noverlap=size-hop,window=window)[1]
        chunks.append(voice.mean(axis=0)[margin*hop:-margin*hop])
        if len(chunks)%10 == 1:
            print(len(chunks),model.get_providers(),flush=True)
    wavfile.write(OUT/'voice.wav',44100,np.concatenate(chunks)[:stereo.shape[1]])


if __name__ == '__main__':
    separate()
