from pathlib import Path
import subprocess
import tempfile
import sys


root = Path(__file__).resolve().parents[1]
folder = root/'制作'
videos = [next((root/'动作参考').glob('*35683241822.mp4'))]
videos.extend(folder/f'复梦天使_固定机位_60fps_{edition}.mp4' for edition in ('第十一版','第十二版'))
clips = [(1830,66,620,'左侧收腿'),(1857,66,1260,'右侧起跳'),(1875,66,920,'中间落地'),
         (6024,90,960,'并脚齐跳'),(8490,156,962,'连续跳步')]
steps = '--v13' in sys.argv
footwork = '--v14' in sys.argv
refinement = '--v17' in sys.argv
self_contact = '--v16' in sys.argv or refinement
fabric = '--v15' in sys.argv or self_contact
if steps:
    videos[1:] = [folder/f'复梦天使_固定机位_60fps_{edition}.mp4' for edition in ('第十二版','第十三版')]
    clips = [(2586,78,710,'侧踢'),(3024,120,961,'踢出与收腿'),(3504,78,967,'向右并步'),
             (3756,126,963,'连续踢腿'),(4281,72,947,'反向并步'),(8934,126,963,'提膝再踢'),
             (9408,78,975,'并步飞吻')]
if footwork:
    clips = [(5250,150,560,'左侧横跳  87.5–90 秒'), (10440,120,940,'中间横跳  174–176 秒'),
             (10440,120,1270,'右侧小跳  174–176 秒')]
if fabric:
    clips = [(8220,120,666,'抬手与翻腕  137–139 秒'), (8940,120,952,'提膝与踢腿  149–151 秒'),
             (9684,96,650,'裙摆与发束  161.4–163 秒'), (10440,120,1296,'小跳落地  174–176 秒')]
    crops = [(416,638,118), (500,766,166), (456,698,240), (472,722,222)]
if self_contact:
    clips = [(8220,120,666,'抬手与指尖  137–139 秒'), (8940,120,952,'提膝与踢腿  149–151 秒'),
             (7974,120,716,'裙摆褶皱  132.9–134.9 秒'), (10440,120,1296,'小跳落地  174–176 秒')]
    crops[2] = (552,846,156)
if refinement:
    clips = [(4520,96,830,'交叉步袖口  75.3–76.9 秒'), (5109,96,646,'收腕袖口  85.2–86.8 秒'),
             (7558,120,948,'旋转裙摆  126–128 秒'), (11142,120,960,'鞠躬裙摆  185.7–187.7 秒')]
    crops = [(480,732,208), (480,732,164), (940,996,72), (950,996,76)]


def render_clip(temp, version, start, count):
    tools = root/'制作工具'
    edition = {13:'第十三版', 14:'第十四版', 15:'第十五版', 16:'第十六版', 17:'第十七版'}[version]
    project = folder/f'复梦天使_全曲_60fps_{edition}.blend'
    output = temp/edition
    first, last = start+1, start+count
    clip = output/f'part_{first:04d}_{last:04d}.mp4'
    if clip.is_file():
        return clip
    command = [str(tools/'blender-5.2.3-windows-x64'/'blender.exe'), '-b', str(project),
               '--python-exit-code', '1', '-P', str(tools/'concert.py'), '--', f'--v{version}',
               '--clip-dir', str(output), '--movie', str(first), str(last)]
    for _ in range(2):
        result = subprocess.run(command, cwd=root)
        if result.returncode == 0:
            return clip
    result.check_returncode()


def text(title,center,color):
    return f"drawtext=fontfile='C\\:/Windows/Fonts/msyhbd.ttc':text='{title}':fontsize=28:fontcolor={color}:x={center}-tw/2:y=23"


def review():
    with tempfile.TemporaryDirectory(prefix='review_', dir=folder) as directory:
        temp = Path(directory)
        for index,(start,count,center,title) in enumerate(clips):
            seek = start//60-1
            offset = start-seek*60
            if fabric or footwork:
                editions = (16,17) if refinement else (15,16) if self_contact else (14,15) if fabric else (13,14)
                sources = [(videos[0],seek,offset)]+[(render_clip(temp,version,start,count),0,0) for version in editions]
                width,height,top = crops[index] if fabric else (520,800,190)
                crop = f'crop={width}:{height}:{center-width//2}:{top},scale=640:980'
                if refinement:
                    crop += ':force_original_aspect_ratio=decrease,pad=640:980:(ow-iw)/2:(oh-ih)/2:0x141025'
                labels = ('第十六版','第十七版') if refinement else ('第十五版','第十六版') if self_contact else ('第十四版','第十五版') if fabric else ('第十三版','第十四版')
            else:
                sources = [(video,seek,offset) for video in videos]
                crop = f'crop=640:980:{center-320}:50'
                labels = ('第十二版','第十三版') if steps else ('第十一版','第十二版')
            inputs = [item for video,second,frame in sources for item in ('-ss',str(second),'-i',str(video))]
            streams = [f'[{channel}:v]trim=start_frame={frame}:end_frame={frame+count},settb=1/30,setpts=N,'
                       f'{crop},setsar=1[out{channel}]' for channel,(_,_,frame) in enumerate(sources)]
            graph = '[out0][out1][out2]hstack=inputs=3:shortest=1,pad=1920:1060:0:80:0x141025,'
            graph += ','.join([text('原片  ·  '+title,320,'0xffe4ad'),text(labels[0],960,'0xd8baff'),
                               text(labels[1]+'  ·  半速',1600,'0x95fff2')])
            subprocess.run(['ffmpeg','-v','error',*inputs,'-filter_complex',';'.join(streams+[graph]),'-an',
                            '-r','30','-fps_mode','cfr','-frames:v',str(count),'-c:v','libx264','-crf','16',
                            '-preset','veryfast','-pix_fmt','yuv420p',str(temp/f'{index}.mp4')],check=True)
        listing = temp/'list.ffconcat'
        listing.write_text(''.join(f'file {index}.mp4\n' for index in range(len(clips))),encoding='ascii')
        result = folder/('复梦天使_密集步法半速对照.mp4' if steps else '复梦天使_跳跃三版半速对照.mp4')
        if footwork:
            result = folder/'复梦天使_横跳半速对照_第十四版.mp4'
        if fabric:
            result = folder/'复梦天使_全身与布料半速对照_第十五版.mp4'
        if self_contact:
            result = folder/'复梦天使_动作与布料半速对照_第十六版.mp4'
        if refinement:
            result = folder/'复梦天使_袖口与裙摆半速对照_第十七版.mp4'
        subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy',
                        '-movflags','+faststart',str(result)],check=True)
        check = subprocess.check_output(['ffmpeg','-v','error','-xerror','-i',str(result),'-f','framecrc','-'])
        assert sum(line.startswith(b'0,') for line in check.splitlines())==sum(item[1] for item in clips)


if __name__=='__main__':
    review()
