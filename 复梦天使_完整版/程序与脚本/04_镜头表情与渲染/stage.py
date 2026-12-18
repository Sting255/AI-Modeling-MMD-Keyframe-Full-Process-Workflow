"""《复梦天使》演唱会舞台搭建。

按官方 MV 的舞台语言重建：紫色演唱会现场、背后带翼爱心徽章、两侧桁架、
顶部舞台灯、垂挂丝带与蝴蝶结、前景举荧光棒的歌迷剪影。
渲染管线与 starlight.py 共用（见 lookdev.py）。
"""
import math
import random
import sys
from pathlib import Path
from math import sin, cos, pi, radians

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lookdev import (
    setup_scene, collection, add_object, node, connect, mix, ramp, surface,
    fresh, luminous, prepare_cast, create_camera, enable_glow,
)

folder = Path(__file__).resolve().parents[1] / '制作'
scene = setup_scene(folder / '场景.blend')

stage = collection('复梦天使 · 舞台')
sky = collection('复梦天使 · 幕布')
crowd = collection('复梦天使 · 观众')
shots = collection('镜头')

# ── 配色：MV 的紫粉演唱会色调 ─────────────────────────────
violet = luminous('舞台紫', (.30, .12, .78))
magenta = luminous('舞台洋红', (1.25, .22, .78))
rose = luminous('舞台玫粉', (1.55, .46, .82))
ice = luminous('荧光白', (1.9, 2.3, 3.2))
mint = luminous('薄荷青', (.22, 1.35, 1.05))
gold = luminous('暖金', (2.6, 1.35, .52))
dark = luminous('桁架黑', (.012, .008, .028))
steel = luminous('机甲 · 暗钢', (.035, .025, .085))
plum = luminous('机甲 · 槿紫', (.087, .046, .17))
facet = luminous('机甲 · 切面', (.18, .095, .33))
orchid = luminous('极光 · 兰紫', (.52, .29, .88))
pearl = luminous('极光 · 珠光', (.93, .74, 1.15))
jade = luminous('极光 · 釉青', (.055, .35, .38))
berry = luminous('极光 · 梅红', (.53, .055, .22))
blush = luminous('极光 · 樱', (.91, .29, .52))

def polygon(group, name, points, faces, material):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.materials.append(material)
    return add_object(group, name, data)


class Panels:
    """同色静态件合批，每个网格只有一种自发光颜色。"""

    def __init__(self):
        self.parts = {}

    def add(self, material, vertices, faces):
        points, indices = self.parts.setdefault(material, ([], []))
        offset = len(points)
        points.extend(vertices)
        indices.extend(tuple(offset + vertex for vertex in face) for face in faces)

    def plate(self, outline, depth, color, thickness=.035, edge=steel):
        face = [(lateral, depth, height) for lateral, height in outline]
        count = len(face)
        area = sum(outline[index-1][0] * outline[index][1] - outline[index-1][1] * outline[index][0]
                   for index in range(count))
        if area < 0:
            face.reverse()
        self.add(color, face, [range(count)])
        if thickness:
            back = [(lateral, depth + thickness, height) for lateral, height in outline]
            if area < 0:
                back.reverse()
            sides = [(index, index + count, count + (index+1) % count, (index+1) % count)
                     for index in range(count)]
            self.add(edge, face + back, sides + [range(2*count-1, count-1, -1)])

    def box(self, center, width, height, depth, color, thickness=.04, edge=steel, cut=0):
        left, right = center[0] - width / 2, center[0] + width / 2
        low, high = center[1] - height / 2, center[1] + height / 2
        corners = [(left, low), (right, low), (right, high), (left, high)]
        if cut:
            corners = [(left+cut, low), (right-cut, low), (right, low+cut), (right, high-cut),
                       (right-cut, high), (left+cut, high), (left, high-cut), (left, low+cut)]
        self.plate(corners, depth, color, thickness, edge)

    def ring(self, center, radius, width, depth, color, start=0, end=360):
        count = max(4, int((end-start)/4))
        points = []
        for index in range(count+1):
            angle = radians(start + (end-start)*index/count)
            for reach in (radius, radius-width):
                points.append((center[0]+reach*cos(angle), depth, center[1]+reach*sin(angle)))
        self.add(color, points, [(index, index+2, index+3, index+1) for index in range(0, count*2, 2)])

    def finish(self, name):
        for material, (points, faces) in self.parts.items():
            polygon(stage, name + ' · ' + material.name, points, faces, material)
        self.parts.clear()


panels = Panels()


def line(name, paths, material, width, group=stage):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.bevel_depth = width
    data.bevel_resolution = 1
    data.materials.append(material)
    for path in paths:
        spline = data.splines.new('POLY')
        spline.points.add(len(path) - 1)
        for point, position in zip(spline.points, path):
            point.co = (*position, 1)
    return add_object(group, name, data)


def disc(group, name, center, radius, material, segments=48):
    points = [(center[0], center[1], center[2])]
    for step in range(segments):
        angle = 2 * pi * step / segments
        points.append((center[0] + cos(angle) * radius, center[1], center[2] + sin(angle) * radius))
    faces = [(0, 1 + step, 1 + (step + 1) % segments) for step in range(segments)]
    return polygon(group, name, points, faces, material)


def star(group, name, center, size, material, points=4, inner=.26, squash=.74):
    vertices = [(center[0], center[1], center[2])]
    for index in range(2 * points):
        angle = index * pi / points
        radius = size * (inner if index % 2 else 1)
        vertices.append((center[0] + cos(angle) * radius * squash, center[1],
                         center[2] + sin(angle) * radius))
    faces = [(0, 1 + index, 1 + (index + 1) % (2 * points)) for index in range(2 * points)]
    return polygon(group, name, vertices, faces, material)


# ── 幕布：紫色渐层 + 星点 ─────────────────────────────────
curtain = fresh('幕布 · 紫夜')
curtain.diffuse_color = (.085, .027, .21, 1)
tree = curtain.node_tree
axis = node(tree, 'SeparateXYZ', -620, 100)
connect(tree, axis.inputs[0], node(tree, 'TexCoord', -850, 80).outputs[0])
gradient = ramp(tree, axis.outputs[2], [
    (0, (.16, .05, .34)), (.16, (.10, .035, .26)), (.42, (.055, .022, .17)),
    (.74, (.026, .012, .095)), (1, (.010, .005, .04)),
], -280, 100, 'EASE')
surface(curtain, gradient)
polygon(sky, '紫夜幕布', [(-24, 9, -1), (24, 9, -1), (24, 9, 13), (-24, 9, 13)], [(0, 1, 2, 3)], curtain)


random.seed(11)
for material in (ice, rose, mint):
    positions = [(random.uniform(-11, 11), random.uniform(6.2, 8.8), random.uniform(.4, 9), .006 + random.random() ** 5 * .05)
                 for _ in range(260)]
    for lateral, depth, height, size in positions:
        star(sky, '星点', (lateral, depth, height), size, material)

# ── 舞台地台 ──────────────────────────────────────────────
floor = fresh('舞台地台')
floor.diffuse_color = (.030, .016, .078, 1)
tree = floor.node_tree
mirror = node(tree, 'BsdfAnisotropic', 100, 40)
mirror.inputs['Roughness'].default_value = 0
mirror.inputs['Color'].default_value = (.20, .13, .34, 1)
base = node(tree, 'Emission', 100, 290)
base.inputs['Color'].default_value = (.030, .016, .078, 1)
addition = node(tree, 'AddShader', 410, 200)
connect(tree, addition.inputs[0], base.outputs[0])
connect(tree, addition.inputs[1], mirror.outputs[0])
connect(tree, node(tree, 'OutputMaterial', 670, 200).inputs[0], addition.outputs[0])
floor.cycles.emission_sampling = 'NONE'
polygon(stage, '舞台地台', [(-30, -20, 0), (30, -20, 0), (30, 9, 0), (-30, 9, 0)], [(0, 1, 2, 3)], floor)
inlay = luminous('地台 · 环形嵌灯', (.24, .072, .46))
for radius in (3.05, 3.16, 3.8):
    paths = []
    for sector in range(12):
        angles = [radians(sector * 30 + 1 + step * 2) for step in range(15)]
        paths.append([(radius * cos(angle), radius * sin(angle), .004) for angle in angles])
    line('地台 · 弧光', paths, inlay, .014 if radius == 3.05 else .007)

# ── 背后带翼爱心徽章 ──────────────────────────────────────
EMBLEM_Y = 5.2
EMBLEM_Z = 3.46
hub = (0, EMBLEM_Z)
for radius, width, depth, color in ((1.69,.46,5.30,dark), (1.63,.33,5.28,berry),
                                    (1.59,.21,5.26,blush), (1.57,.035,5.24,rose),
                                    (1.38,.045,5.23,magenta), (1.20,.05,5.29,orchid)):
    panels.ring(hub, radius, width, depth, color)
for step in range(24):
    angle = step * 15
    panels.ring(hub, 1.81, .055, 5.34, mint if step%6 == 0 else facet, angle+1, angle+12)
    panels.ring(hub, 1.32, .06, 5.21, dark, angle, angle+2)
for side in (-1, 1):
    def wing(profile, depth, color, thickness=.045):
        panels.plate([(side * lateral, EMBLEM_Z + height) for lateral, height in profile],
                     depth, color, thickness)

    wing([(1.04,-.45),(2.6,.48),(3.38,.06),(2.22,-1.38),(1.2,-1.49)], 5.53, steel, .18)
    wing([(1.12,-.54),(2.62,.34),(3.2,.04),(2.15,-1.26),(1.32,-1.36)], 5.49, jade)
    wing([(1.37,-.96),(3.14,.025),(2.12,-1.20)], 5.46, facet)
    for index in range(4):
        lateral = 1.85 + index*.16
        wing([(lateral,-.91),(lateral+.07,-.91),(lateral+.16,-.73),(lateral+.09,-.73)], 5.40, dark)
    for index, (reach, lift, bottom) in enumerate(((2.88,-.41,-.69),(3.73,.51,-.30),(3.82,1.93,.16))):
        tip = (reach, lift)
        root = (1.27, bottom+.21)
        base_height = bottom+.77
        depth = 5.17-index*.10
        wing([root,(1.65,base_height),(reach-.14,lift+.06),tip,(reach-.06,lift-.13),
              (2.04,bottom),(1.50,bottom-.04)], depth, dark, .10)
        wing([(1.38,bottom+.23),(1.72,base_height-.07),(reach-.12,lift-.005),
              (2.05,bottom+.07),(1.61,bottom+.05)], depth-.018, (jade,orchid,pearl)[index])
        wing([(1.56,bottom+.15),(reach-.12,lift-.005),(2.05,bottom+.07)], depth-.032,
             (mint,violet,orchid)[index])
        wing([(1.67,base_height-.12),(1.72,base_height-.07),(reach-.12,lift-.005)], depth-.036, ice)
    pivot = (side*1.83, EMBLEM_Z+.26)
    for radius, color, depth in ((.47,dark,4.90),(.414,blush,4.89),(.348,plum,4.88)):
        panels.ring(pivot, radius, radius-.01, depth, color)
    curl = []
    for step in range(90):
        angle = radians(140 + step*5)
        radius = .325 - step*.0033
        curl.append((pivot[0]+side*radius*cos(angle),4.83,pivot[1]+radius*sin(angle)))
    line('羽翼 · 涡旋', [curl], rose, .037)
    wing([(.76,-1.37),(1.69,-1.21),(2.97,-1.57),(2.54,-1.77),(2.81,-2.13),
          (1.8,-1.84),(1.36,-1.91)], 5.12, steel, .12)
    wing([(.88,-1.4),(1.67,-1.29),(2.79,-1.58),(2.4,-1.72),(2.63,-2.01),
          (1.82,-1.76),(1.39,-1.82)], 5.09, berry)
    wing([(1.52,-1.55),(1.69,-1.29),(2.78,-1.58),(2.4,-1.72)], 5.06, blush)
    wing([(1.56,-1.50),(1.72,-1.82),(2.04,-1.44)], 5.04, plum)
    wing([(.32,-1.57),(.57,-1.74),(1.84,-1.86),(1.68,-1.34)], 4.93, plum)
    wing([(.58,-1.62),(1.68,-1.34),(1.70,-1.40)], 4.90, orchid)
    star(stage, '绶带 · 星芒', (side*1.41,4.87,1.84), .12, mint)
panels.finish('徽章')


def heart(scale, depth, material, name):
    points = []
    for step in range(121):
        t = 2 * pi * step / 120
        x = 16 * sin(t) ** 3
        z = 13 * cos(t) - 5 * cos(2 * t) - 2 * cos(3 * t) - cos(4 * t)
        points.append((x * scale, depth, EMBLEM_Z + .10 + z * scale))
    return line(name, [points], material, .05)


heart(.061, EMBLEM_Y - .02, berry, '徽章 · 爱心衬底')
heart(.056, EMBLEM_Y - .08, rose, '徽章 · 爱心')
heart(.045, EMBLEM_Y - .14, ice, '徽章 · 爱心描边')
star(stage, '徽章 · 晨星', (0,4.92,EMBLEM_Z), .41, mint)
star(stage, '徽章 · 晨星内芯', (0,4.90,EMBLEM_Z), .25, ice)
star(stage, '徽章 · 冠冕', (0,4.94,EMBLEM_Z+1.65), .33, rose)

# ── 桁架 ──────────────────────────────────────────────────
def truss(x, depth, bottom, top, width=.34):
    paths = []
    for offset in (-width / 2, width / 2):
        for offset_y in (0, width):
            paths.append([(x + offset, depth + offset_y, bottom), (x + offset, depth + offset_y, top)])
    steps = int((top - bottom) / .46)
    for step in range(steps):
        z0 = bottom + step * .46
        z1 = z0 + .46
        flip = 1 if step % 2 else -1
        paths.append([(x - width / 2 * flip, depth, z0), (x + width / 2 * flip, depth, z1)])
        paths.append([(x - width / 2, depth, z0), (x - width / 2, depth + width, z1)])
        paths.append([(x + width / 2, depth, z0), (x + width / 2, depth + width, z1)])
    return paths


for side in (-1, 1):
    for depth in (2.2, 5.6):
        line('桁架 · 立柱', truss(side * 5.4, depth, 0, 6.4), dark, .028)
line('桁架 · 顶梁', [[(-5.6, depth, 6.25), (5.6, depth, 6.25)] for depth in (2.2, 5.6)], dark, .05)
for depth in (2.2, 5.6):
    paths = []
    steps = 24
    for step in range(steps):
        x0 = -5.6 + step * (11.2 / steps)
        x1 = x0 + 11.2 / steps
        flip = 1 if step % 2 else -1
        paths.append([(x0, depth, 6.25), (x0 + (x1 - x0) / 2, depth, 6.25 + .42 * flip), (x1, depth, 6.25)])
    line('桁架 · 顶梁斜撑', paths, dark, .026)
    line('桁架 · 顶梁上弦', [[(-5.6, depth, 6.67), (5.6, depth, 6.67)]], dark, .05)

# ── 舞台灯：顶部一排 + 地面两排 ───────────────────────────
for tier in range(3):
    height = .16 * (tier+1)
    depth = 3.18 + .41*tier
    for section in range(-4,5):
        center = 1.22*section
        panels.box((center, height/2),1.216,height,depth,dark,.45,plum,.022)
        panels.box((center,height-.08),1.16,.106,depth-.012,steel,.016,facet,.02)
        panels.box((center,height-.014),1.188,.023,depth-.018,facet,.02)
        panels.box((center,height-.055),.81,.015,depth-.023,orchid if tier==2 else violet,.016)
        for side in (-1,1):
            panels.box((center+side*.52,height-.078),.052,.035,depth-.026,jade,.02)
for side in (-1,1):
    for index in range(4):
        center = side*(3.02+.67*index)
        height = .79+.18*index
        panels.box((center,height/2),.652,height,2.72,dark,.5,plum,.06)
        panels.box((center,height/2),.582,height-.08,2.69,plum,.035,facet,.04)
        panels.box((center,height/2),.488,height-.17,2.66,steel,.031,dark,.065)
        for slot in range(5):
            panels.box((center,.20+.056*slot),.31,.024,2.64,dark,.025)
        panels.box((center,height-.15),.32,.047,2.63,mint if index%2 else magenta,.03)
    for column in range(2):
        lateral = side*(3.3+column*1.24)
        depth = 4.34-column*.67
        height = 2.28+column*2.66
        panels.box((lateral,height/2),1.0,height,depth,dark,.48,plum,.18)
        panels.box((lateral,height/2),.89,height-.13,depth-.035,facet,.05,steel,.14)
        panels.box((lateral,height/2),.83,height-.19,depth-.07,steel,.04,plum,.11)
        for panel in range(2+column*2):
            axis = (lateral, .65+panel*1.18)
            for radius, width, color, inset in ((.381,.377,dark,.09),(.34,.024,orchid,.102),
                                               (.293,.12,plum,.11),(.15,.145,facet,.122),(.112,.11,steel,.13)):
                panels.ring(axis,radius,width,depth-inset,color)
            for angle in (40,160,280):
                panels.ring(axis,.352,.044,depth-.142,jade if panel%2 else blush,angle,angle+50)
            for step in range(6):
                panels.box((lateral+(step-2.5)*.104,axis[1]+.458),.079,.032,depth-.089,
                           mint if step==panel else facet,.025)
        for border in (-1,1):
            panels.box((lateral+.46*border,height/2),.025,height-.45,depth-.09,
                       magenta if column else jade,.044)
    for offset in (0,.24):
        rail = [(side*(5.03-offset),2.13,.19),(side*(5.03-offset),2.13,3.55),
                (side*(4.3-offset),2.13,4.28),(side*(4.3-offset),2.13,5.95)]
        line('侧台 · 折角灯槽',[rail],dark,.078)
        line('侧台 · 光纤',[[(lateral,depth-.065,height) for lateral,depth,height in rail]],
             mint if offset else magenta,.027)
    for index in range(6):
        height = 1.34+index*.278
        lateral = side*2.59
        panels.plate([(lateral,height),(lateral+side*.23,height+.10),(lateral+side*.23,height+.16),
                      (lateral,height+.06)],4.61,facet if index%3 else jade)
    for section in range(5):
        center = side*(3.4+.52*section)
        panels.box((center,.087),.51,.17,-2.88,steel,.41,plum,.034)
        panels.box((center,.11),.4,.025,-2.90,magenta if section%2 else mint,.035)
panels.finish('阶台')


def lamp(position, tint, size=.20):
    lateral, depth, height = position
    direction = 1 if height < 3 else -1
    base = height - direction*size*1.29
    panels.box((lateral,base),size*2.36,size*.41,depth-.036,dark,size*1.62,plum,size*.09)
    panels.box((lateral,base),size*1.94,size*.115,depth-.048,facet,.02)
    for side in (-1,1):
        panels.box((lateral+side*size*.975,height-direction*size*.49),size*.28,size*1.45,
                   depth,dark,size*1.06,facet,size*.09)
        panels.box((lateral+side*size*.97,height),size*.134,size*.18,depth-.02,orchid,.024)
    panels.box((lateral,height),size*1.76,size*1.71,depth-.055,steel,size*1.42,dark,size*.39)
    for radius, width, color, inset in ((.88,.23,dark,.08),(.78,.12,facet,.09),(.71,.15,plum,.10),
                                        (.61,.27,berry if tint in (magenta,rose) else jade,.11)):
        panels.ring((lateral,height),size*radius,size*width,depth-inset,color)
    for angle in range(0,360,90):
        panels.ring((lateral,height),size*.82,size*.058,depth-.095,orchid,angle+5,angle+36)
    core = disc(stage, '灯芯', (0, 0, 0), size * .54, tint, 32)
    core.location = (lateral,depth-.13,height)
    core.visible_shadow = False
    if direction < 0:
        line('灯架', [[position,(lateral,depth,6.25)]], dark, .043)
    return core


for index in range(9):
    x = -4.4 + index * 1.1
    tint = [ice, magenta, rose, mint][index % 4]
    lamp((x, 2.25, 5.77), tint, .245)
for index in range(7):
    x = (index-3)*1.22
    lamp((x, 3.98, .79), rose if index % 2 else ice, .208)
panels.finish('灯具')

# ── 垂挂丝带与蝴蝶结 ──────────────────────────────────────
def ribbon(x0, x1, depth, z, sag, material, width=.035):
    points = []
    for step in range(49):
        ratio = step / 48
        points.append((x0 + (x1 - x0) * ratio, depth, z - sag * sin(pi * ratio)))
    return line('丝带', [points], material, width)


def bow(center, size, material):
    x, y, z = center
    paths = []
    for side in (-1, 1):
        loop = []
        for step in range(33):
            angle = 2 * pi * step / 32
            reach = sin(angle / 2)
            loop.append((x + side * size * reach * 1.05,
                         y,
                         z + size * .58 * sin(angle) * reach))
        paths.append(loop)
        paths.append([(x, y, z), (x + side * size * .34, y, z - size * .62),
                      (x + side * size * .58, y, z - size * 1.12)])
    line('蝴蝶结', paths, material, .022)
    return disc(stage, '蝴蝶结 · 结', (x, y - .01, z), size * .17, material, 14)


random.seed(5)
for index in range(7):
    x0 = -5.2 + index * 1.5
    x1 = x0 + 1.5
    ribbon(x0, x1, 2.15, 6.05, .42 + (index % 3) * .16, [rose, mint, magenta][index % 3])
for index in range(5):
    x = -4.2 + index * 2.1
    bow((x, 2.12, 5.45 - (index % 2) * .5), .30, [magenta, ice, rose][index % 3])

# 背景幕布前的垂带
for index in range(8):
    x = -6.4 + index * 1.6
    ribbon(x, x + 1.6, 5.05, 6.6, .5 + (index % 2) * .3, violet if index % 2 else magenta, .022)

# ── 前景观众：举荧光棒的歌迷剪影 ──────────────────────────
silhouette = luminous('观众剪影', (.006, .003, .016))
stick_white = luminous('荧光棒 · 白', (1.6, 1.9, 2.6))
stick_pink = luminous('荧光棒 · 粉', (2.2, .55, 1.25))
stick_mint = luminous('荧光棒 · 青', (.35, 1.9, 1.45))

random.seed(23)
for row, (depth, scale, count) in enumerate([(-8.25, .82, 21), (-9.45, .96, 19), (-10.6, 1.12, 17)]):
    for index in range(count):
        spread = 10.5 + row * 2.4
        x = -spread / 2 + (index + random.uniform(-.3, .3)) * spread / count
        # 中间留出缺口，别把 C 位挡住
        if abs(x) < 1.15 + row * .25:
            x = math.copysign(1.15 + row * .25 + random.uniform(0, .5), x or 1)
        height = random.uniform(.76, .95) * scale
        # 头 + 肩
        disc(crowd, '观众 · 头', (x, depth, height), .115 * scale, silhouette, 18)
        body = [(x - .26 * scale, depth, -1.2), (x + .26 * scale, depth, -1.2),
                (x + .21 * scale, depth, height - .16 * scale), (x - .21 * scale, depth, height - .16 * scale)]
        polygon(crowd, '观众 · 身', body, [(0, 1, 2, 3)], silhouette)
        # 举起的手臂 + 荧光棒
        for arm in (-1, 1):
            if random.random() < .28:
                continue
            shoulder = (x + arm * .17 * scale, depth, height - .2 * scale)
            lean = random.uniform(-.32, .32)
            reach = random.uniform(.42, .66) * scale
            hand = (shoulder[0] + lean * .35 * scale, depth, shoulder[2] + reach)
            line('观众 · 臂', [[shoulder, hand]], silhouette, .05 * scale, crowd)
            tilt = lean * .9
            tip = (tilt * .5 * scale, 0, .46 * scale)
            stick = line('荧光棒', [[(0, 0, 0), tip]], random.choice([stick_white, stick_pink, stick_white, stick_mint]),
                         .026 * scale, crowd)
            stick.location = hand

bpy.ops.object.select_all(action='DESELECT')
for group in (stage, crowd):
    for obj in group.objects:
        if obj.type == 'CURVE':
            obj.select_set(True)
bpy.context.view_layer.objects.active = stick
bpy.ops.object.convert(target='MESH')
bpy.ops.object.select_all(action='DESELECT')

# ── 角色 ──────────────────────────────────────────────────
cast = prepare_cast()

# ── 镜头 ──────────────────────────────────────────────────
wide = create_camera('镜头 A · 舞台全景', 30, (0, -13.25, 2.94), (0, .4, 2.38), shots, fstop=11)
mid = create_camera('镜头 B · 三人中景', 50, (0, -6.5, 1.24), (0, -.1, .96), shots, fstop=9)
portrait = create_camera('镜头 C · 德蕾琪娜主镜', 78, (0, -3.9, 1.19), (0, -.76, 1.10), shots, fstop=8)
low = create_camera('镜头 D · 仰拍舞台', 26, (0, -7.4, .62), (0, .6, 2.42), shots, fstop=11)
side_left = create_camera('镜头 E · 左侧中景', 55, (-2.15, -6.95, 1.44), (-.16, .1, .96), shots, fstop=9)
side_right = create_camera('镜头 F · 右侧中景', 55, (2.15, -6.95, 1.44), (.16, .1, .96), shots, fstop=9)
dolly = create_camera('镜头 G · 侧向推轨', 40, (-2.0, -7.4, 1.66), (0, -.2, 1.28), shots, fstop=10)
for camera, actor in zip((wide, mid, portrait, low, side_left, side_right, dolly), (0, 0, 0, 0, 2, 1, 0)):
    camera.data.dof.focus_object = cast[actor].parent
    camera.data.dof.focus_subtarget = '頭'

enable_glow(scene)
scene.camera = wide
scene.frame_start = 1
scene.frame_end = 5723
scene.frame_set(1)

bpy.ops.wm.save_as_mainfile(filepath=str(folder / '复梦天使_舞台.blend'))

if '--still' in sys.argv:
    scene.render.resolution_percentage = 50
    scene.cycles.samples = 6
    for camera, name in zip((wide, mid, portrait, low, side_left, side_right, dolly), 'ABCDEFG'):
        scene.camera = camera
        scene.render.filepath = str(folder / '分镜测试' / f'舞台_{name}.png')
        bpy.ops.render.render(write_still=True)
