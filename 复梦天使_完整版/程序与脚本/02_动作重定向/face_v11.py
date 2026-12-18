import numpy as np


VOWELS = 'aieou'
VERSE = (
    (11.988,14.795,'uaaEaoeeiei'),
    (14.795,18.17,'EUEiaouaaa'),
    (18.17,21.189,'eeaioaueeea'),
    (21.189,22.515,'oieeou'),
    (27.761,30.443,'oiiaeU iieeu au'),
    (30.443,33.55,'aaieaieiai'),
    (33.55,36.258,'iUai oa'),
    (98.046,100.955,'eieoa iiieu a'),
    (100.955,104.109,'oiioeoaaeea'),
    (104.109,106.75,'eEAeaEoeo'),
    (106.75,109.843,'eae eio aA'),
    (110.43,113.47,'aeOeeaiiu aee'),
    (113.47,116.487,'aoeeeua'),
    (116.487,119.7,'ieeiu eeieEi'),
    (119.7,121.733,'eUuaoa'),
)


def phrases():
    yield from VERSE
    for start,second,end in [(36.703,40.873,47.973),(122.503,126.625,133.793)]:
        yield start,second,'eo oae e iaao'
        yield second,second+3.2,'auiaauo'
        yield second+3.2,end,'ieUeaeo'
    for first,next_line,third,bridge,angel,last,hook,echo,end in [
        (49.324,54.699,61.573,67.369,70.551,71.839,73.223,76.831,77.371),
        (135.674,141.012,147.693,153.492,155.949,156.673,159.359,162.766,164.35)
    ]:
        yield first,next_line,'auaeeoiae'+('uo' if first<100 else 'ie')
        yield next_line,third-1.65,'iuiaaueuiAe' if first<100 else 'euaeao iiiAe'
        yield third-1.65,third,'iii ee'
        yield third,bridge,'iiaeOeaa oeo'
        yield bridge,angel,'aaeiee'
        yield angel,last,'eeia o'
        yield last,hook-.13,'aa iioe'
        yield hook,echo,'ieiE'
        yield echo,end,'iEiE'


def articulation(seconds,stereo):
    def spectrum(signal):
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(signal,400),800)[::400]
        return abs(np.fft.rfft(windows[:len(seconds)]*np.hanning(800)))[:,20:215]

    left,right = stereo.T
    center = np.maximum(spectrum(left+right)-.85*spectrum(left-right),0)
    power = np.linalg.norm(center,axis=1)
    floor,top = np.percentile(power,[17,94])
    energy = np.clip((power-floor)/max(top-floor,1e-6),0,1)
    energy = np.convolve(energy,[.2,.6,.2],'same')
    mouth = np.zeros((len(seconds),5))
    closure = np.ones_like(seconds)
    for start,end,code in phrases():
        code = code.replace(' ','')
        boundaries = np.linspace(start,end,len(code)+1)
        radius = min(.125,.36*(boundaries[1]-start))
        for index,instant in enumerate(boundaries[1:-1],1):
            candidates = np.flatnonzero(abs(seconds-instant)<radius)
            score = energy[candidates]+.55*((seconds[candidates]-instant)/radius)**2
            boundaries[index] = seconds[candidates[score.argmin()]]
        for letter,onset,finish in zip(code,boundaries,boundaries[1:]):
            width = min(.075,(finish-onset)*.38)
            shape = np.interp(seconds-onset,[-width,0,width,finish-onset-width,finish-onset+width],
                              [0,.42,1,1,0])
            if letter.isupper():
                closure *= np.interp(seconds-onset,[-.07,-.025,.005,width],[1,0,0,1])
            mouth[:,VOWELS.index(letter.lower())] += shape
    mouth /= np.maximum(1,mouth.sum(axis=1,keepdims=True))
    mouth *= (closure*(.26+.74*np.sqrt(energy)))[:,None]
    return mouth.sum(axis=1),mouth


def perform(seconds,actor,volume,mouth,reactions):
    rng = np.random.default_rng(1100+actor)
    look,joy,spark = reactions.clip([-1,0,0],[1,1,1]).T

    def pulse(events,width):
        return np.max([np.exp(-((seconds-time)/width)**2) for time in events],axis=0)

    chorus = np.interp(seconds,[48,49,77.4,78,134,135,164.4,165],[0,1,1,0,0,1,1,0])
    emphasis = np.convolve(volume,np.hanning(17)/8,'same')
    lift = pulse([start-.09 for start,_,_ in phrases()],.26)
    wink = pulse([[27.6,81.4,114,150.1],[20.85,52.55,75.92,137.9,174.2],
                  [32.4,89.8,119.4,158.5]][actor],.105)
    delight = pulse([[31.82,101.08,143.21,174.74],[31.04,101.07,142.4,178.62],
                     [31.49,101.1,143.57,155.48]][actor],.18)
    happy = np.maximum(.88*delight,.93*joy)
    breath = pulse([22.62,36.32,48.14,77.65,109.98,121.94,134.08,164.65],.38)
    blink = np.zeros_like(seconds)
    for instant in np.cumsum(rng.uniform(2.1,5.2,95)):
        nearby = np.flatnonzero(abs(seconds-instant)<.46)
        if not nearby.size:
            break
        cost = (spark+happy+wink+.25*emphasis-.52*breath)[nearby]+.28*abs(seconds[nearby]-instant)
        when = seconds[nearby[cost.argmin()]]
        blink = np.maximum(blink,np.interp(seconds-when,[-.08,-.01,.022,.078,.155],[0,.97,1,.46,0]))
    blink *= (1-happy)*(1-wink)*(1-.85*spark)
    happy *= 1-wink
    opened = np.clip(1-blink-happy-wink,0,1)
    anchors = np.arange(0,195,1.45)
    warmth = np.interp(seconds,anchors,rng.uniform(.04,.22,len(anchors)))
    smile = np.clip(.17+warmth+.19*chorus+.18*emphasis+.32*happy+.24*wink+.23*spark-.13*breath,0,.94)
    strength = [.69,1,.74][actor]+[.21,0,.21][actor]*chorus
    wide,front,mid,round_o,round_u = (mouth*strength[:,None]).T
    spread = smile*(1-.85*(round_o+round_u))
    values = {
        'まばたき':blink,'笑い':happy,'ウィンク右' if actor==1 else 'ウィンク':wink,
        '下眼上':(.06+.27*smile)*opened,'びっくり':(.18*lift+.21*spark)*opened,
        'にこり':.46*smile,'上':.06+.24*lift+.15*emphasis+.12*spark,
        '上左' if actor!=1 else '上右':.16*wink+.07*lift,
        '悲し':.21*breath+.08*(1-chorus)*(1-emphasis),
        '口角上げ':spread,'口角上げ左':.12*wink,'口横広げ':.09*spread+.09*front,
        'あ':.87*wide+.09*mid,'い':.64*front,'え':.71*mid,'お':.78*round_o,'う':.63*round_u,
        'ワ':.13*wide*happy,
    }
    glances = np.cumsum(rng.uniform(.56,1.85,360))
    times = np.repeat(glances,2)+np.tile([-.057,.039],len(glances))

    def fixation(scale):
        offsets = rng.uniform(-scale,scale,len(glances)+1)
        return np.interp(seconds,times,np.repeat(offsets,2)[1:-1])

    free = (1-.87*spark)*np.clip(1-abs(look)*3,.15,1)
    yaw = np.interp(seconds+.063,seconds,look)+free*(fixation(.049)+.029*wink)
    pitch = free*(fixation(.033)+.028*lift-.045*breath)+.017*blink
    return values,np.column_stack((pitch,np.zeros_like(seconds),yaw.clip(-.27,.27)))
