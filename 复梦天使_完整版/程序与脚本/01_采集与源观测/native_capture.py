import sys
import capture_dense3d as capture


WINDOWS = [(0, 5), (32, 37), (87, 90), (115, 118), (124, 131)]


def run():
    full = '--full' in sys.argv
    root = capture.DEST.parents[1] / '原生60帧'
    capture.DEST = root / ('全曲' if full else '试拍')
    capture.DEST.mkdir(parents=True, exist_ok=True)
    if (capture.DEST / 'dense70.npz').exists():
        return
    spans = [(max(0, start-.5), end+.5) for start, end in WINDOWS]
    if full:
        spans = list(zip([end for start, end in spans], [start for start, end in spans[1:]]+[11446/60]))
    capture.SEGMENTS = [(start, end, 'CBW') for start, end in spans]
    capture.torch.backends.cuda.matmul.allow_tf32 = True
    capture.torch.backends.cudnn.allow_tf32 = True
    capture.capture()


if __name__ == '__main__':
    run()
