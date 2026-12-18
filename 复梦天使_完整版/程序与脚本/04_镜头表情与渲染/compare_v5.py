from pathlib import Path
import subprocess
import sys
import tempfile


root = Path(__file__).resolve().parents[1]
source = next((root/'动作参考').glob('*35683241822.mp4'))
version = next((f'第{digit}版' for number,digit in zip(range(10,5,-1),'十九八七六') if f'--v{number}' in sys.argv),'第五版')
if '--v11' in sys.argv:
    version = '第十一版'
if '--v12' in sys.argv:
    version = '第十二版'
if '--v13' in sys.argv:
    version = '第十三版'
chinese = version in ('第十版','第十一版','第十二版','第十三版')
movie = root/'制作'/f'复梦天使_成片_60fps_{version}.mp4'
target = root/'制作'/f'原片与{version}_原速对照.mp4'
sections = [(6,4,'开场迎接'),(19,6,'接力亮相与比心'),(33,5,'牵手与鞠躬'),(45,3,'换位'),
            (82,4,'转头回应'),(101,3,'起跳落地'),(140,3,'快速挥手'),(182,6,'牵手谢幕')]
if version in ('第六版','第七版'):
    sections = [(6,4,'开场迎接'),(19,6,'接力亮相与比心'),(30,8,'轮流跳起与牵手鞠躬'),(45,4,'交叉换位'),
                (82,4,'转头回应'),(95,5,'转身与抬腿'),(115,4,'前后交错'),(140,4,'快速挥手'),(182,8,'牵手谢幕')]
if version in ('第七版','第八版','第九版'):
    sections = [(6,4,'开场迎接'),(19,6,'接力亮相与比心'),(30,9,'轮流起跳、牵手与后撤'),
                (43,6,'伸腿与交叉换位'),(79,7,'托手与转头回应'),(95,8,'转身、交错与齐跳'),
                (115,7,'前后换位与后撤'),(140,5,'连续跳步'),(159,4,'转身回望'),(182,8,'牵手谢幕')]


if chinese:
    sections = [(19,5,'亮相与比心'),(29,5,'接力起跳与落地'),(35,5,'牵手与后撤'),(54,5,'连续弹跳'),
                (67,4,'踏步与举手'),(95,8,'换位与齐跳'),(140,7,'连续跳步与挥手'),(154,4,'侧身回应'),
                (174,5,'转身与合拍'),(182,8,'牵手谢幕')]

reference = '原片'
if '--previous' in sys.argv:
    reference = {'第九版':'第八版','第十版':'第九版','第十一版':'第十版','第十二版':'第十一版','第十三版':'第十二版'}[version]
    source = root/'制作'/f'复梦天使_成片_60fps_{reference}.mp4'
    target = root/'制作'/f'{reference}与{version}_动作对照.mp4'
    sections = [(30,4,'轮流起跳'),(35,4,'牵手与后撤'),(45,4,'交叉换位'),(95,4,'转身与抬腿'),
                (125,3,'裙摆跟随'),(131,5,'连续屈膝'),(144,4,'挥手与收腕'),(159,7,'转身与落脚'),(183,7,'谢幕')]

if version == '第十三版':
    sections = [(42,6,'伸腿与交叉换位'),(49,4,'连续踢腿'),(55,5,'连续弹跳与并步'),(62,3,'收膝再踢'),(68,5,'踏步举手'),
                (76,6,'错位托手与穿行'),(86,4,'飞吻与踏拍'),(95,4,'转身与抬腿'),
                (129,4,'屈膝与交错后撤'),(141,5,'连续跳步与收腕'),(148,4,'踢腿与回收'),(153,6,'侧身弹跳与展臂换位')]
    assert sum(duration for start,duration,title in sections) == 56


def label(text,position,color='white'):
    return f"drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='{text}':fontsize=26:fontcolor={color}:x={position}:y=15"


def slow_details():
    clips = [(1897,900,'起跳与重心'),(2007,760,'交手与收腕'),(5811,890,'左膝与落脚'),
             (7577,840,'下蹲与裙摆'),(7957,1090,'右膝与换步'),(8049,950,'左膝与后撤'),
             (8761,910,'肩肘与手势'),(9775,1170,'交手与跟随'),(9904,780,'转身与落脚')]
    destination = root/'制作'/f'{reference}与{version}_半速近景.mp4'
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        for index,(frame,center,title) in enumerate(clips):
            start = (frame-1-42)/60
            inputs = [value for path in (source,movie) for value in ['-ss',f'{start:.6f}','-t','1.4','-i',str(path)]]
            crop = f'crop=960:960:{center-480}:82,settb=1/60,setpts=2*N'
            filters = f'[0:v]{crop}[left];[1:v]{crop}[right];[left][right]hstack=shortest=1,pad=1920:1016:0:56:0x141025,'
            filters += ','.join([label(reference,'28','0xd8baff'),label(version,'w-text_w-28','0x95fff2'),
                                 label(f'{(frame-1)/60:.2f} s    {title}    0.5×','(w-text_w)/2')])
            subprocess.run(['ffmpeg','-v','error',*inputs,'-filter_complex',filters,'-an','-r','30','-fps_mode','cfr',
                            '-frames:v','84','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p',
                            str(folder/f'{index}.mp4')],check=True)
        listing = folder/'clips.ffconcat'
        listing.write_text(''.join(f'file {index}.mp4\n' for index in range(len(clips))),encoding='ascii')
        subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(listing),'-c','copy',
                        '-movflags','+faststart',str(destination)],check=True)


if '--slow' in sys.argv:
    assert '--previous' in sys.argv and version in ('第九版','第十二版','第十三版')
    slow_details()
    sys.exit()


if '--fixed' in sys.argv:
    assert chinese and reference=='原片'
    movie = root/'制作'/f'复梦天使_固定机位_60fps_{version}.mp4'
    version += '固定机位'
    target = root/'制作'/f'原片与{version}_原速对照.mp4'

graph = '[0:v]settb=1/60,setpts=N,scale=960:540[reference];[1:v]settb=1/60,setpts=N,scale=960:540[dance];'
graph += '[reference][dance]hstack=shortest=1,pad=1920:596:0:56:0x141025,'
graph += ','.join([label(reference,'28','0xd8baff'),label(version,'w-text_w-28','0x95fff2')])
if '--full' in sys.argv:
    full = root/'制作'/f'{reference}与{version}_全曲同步对照.mp4'
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(source),'-i',str(movie),'-filter_complex',graph+'[video]',
                    '-map','[video]','-map','1:a:0','-c:a','copy','-c:v','h264_nvenc','-preset','p5','-cq','16','-b:v','0',
                    '-r','60','-fps_mode','cfr','-pix_fmt','yuv420p','-movflags','+faststart',str(full)],check=True)
    sys.exit()

with tempfile.TemporaryDirectory() as directory:
    temp = Path(directory)
    for index,(start,duration,title) in enumerate(sections):
        inputs = [value for path in (source,movie) for value in ['-ss',str(start),'-t',str(duration),'-i',str(path)]]
        section_graph = graph+','+label(f'{start} s    {title}','(w-text_w)/2')
        subprocess.run(['ffmpeg','-v','error',*inputs,'-filter_complex',section_graph,'-an','-c:v','libx264','-crf','16','-preset','veryfast',
                        '-r','60','-fps_mode','cfr','-pix_fmt','yuv420p',str(temp/f'{index}.mp4')],check=True)
    listing = temp/'list.ffconcat'
    listing.write_text(''.join(f'file {index}.mp4\n' for index in range(len(sections))),encoding='ascii')
    soundtrack = movie if chinese else source
    parts = [f'[1:a]atrim=start={start}:duration={duration},asetpts=PTS-STARTPTS,afade=t=in:d=0.03,afade=t=out:st={duration-.05}:d=0.05[clip{index}]' for index,(start,duration,title) in enumerate(sections)]
    parts.append(''.join(f'[clip{index}]' for index in range(len(sections)))+f'concat=n={len(sections)}:v=0:a=1[audio]')
    subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(listing),'-i',str(soundtrack),'-filter_complex',';'.join(parts),
                    '-map','0:v','-map','[audio]','-c:v','copy','-c:a','aac','-b:a','224k','-movflags','+faststart',str(target)],check=True)
