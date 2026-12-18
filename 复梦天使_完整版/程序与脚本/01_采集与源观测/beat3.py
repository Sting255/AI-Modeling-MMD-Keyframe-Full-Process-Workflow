import subprocess, numpy as np
src = r"E:\MMD\动作参考\ReDreaming Angel 复梦天使丨兔宝的舞蹈学习计划_35683241822.mp4"
ff  = r"C:\Users\USER\AppData\Local\Programs\ffmpeg\bin\ffmpeg.exe"
sr=22050
raw = subprocess.run([ff,"-v","error","-i",src,"-ac","1","-ar",str(sr),"-f","f32le","-"],capture_output=True,check=True).stdout
x = np.frombuffer(raw,dtype=np.float32)
beats = np.load(r"E:\MMD\pose\beats.npy")
bar = 4  # beats per bar
nb = len(beats)//bar
rms=[]
for b in range(nb):
    t0=beats[b*bar]; t1=beats[(b+1)*bar] if (b+1)*bar < len(beats) else len(x)/sr
    seg=x[int(t0*sr):int(t1*sr)]
    rms.append(float(np.sqrt((seg**2).mean())))
rms=np.array(rms)
# high-frequency energy (brightness) per bar
print("bars",nb)
for b in range(0,nb,4):
    chunk=rms[b:b+4]
    t=beats[b*bar]
    print(f"bar {b+1:3d}  t={t:6.2f}s  rms={chunk.mean():.3f}  "+"#"*int(chunk.mean()*120))
