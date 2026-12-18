#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <fcntl.h>
#include <io.h>

struct Vec {
    double x, y, z;
    Vec operator+(Vec other) const { return {x+other.x, y+other.y, z+other.z}; }
    Vec operator-(Vec other) const { return {x-other.x, y-other.y, z-other.z}; }
    Vec operator*(double scale) const { return {x*scale, y*scale, z*scale}; }
    double dot(Vec other) const { return x*other.x + y*other.y + z*other.z; }
    Vec cross(Vec other) const { return {y*other.z-z*other.y, z*other.x-x*other.z, x*other.y-y*other.x}; }
    double length() const { return std::sqrt(dot(*this)); }
    Vec unit() const { return *this * (1.0 / std::max(length(), 1.e-12)); }
    Vec capped(double maximum) const {
        return dot(*this) > maximum*maximum ? unit()*maximum : *this;
    }
};

struct Quat {
    double scalar = 1;
    Vec axis = {};
    Quat inverse() const { return {scalar, axis*(-1)}; }
    Quat operator*(Quat other) const {
        return {scalar*other.scalar-axis.dot(other.axis),
                other.axis*scalar+axis*other.scalar+axis.cross(other.axis)};
    }
    Vec rotate(Vec point) const {
        return point + axis.cross(point*scalar + axis.cross(point))*2;
    }
    Quat normalized() const {
        double scale = 1.0/std::sqrt(scalar*scalar+axis.dot(axis));
        return {scalar*scale, axis*scale};
    }
};

struct Joint {
    double parent, anchor;
    Vec head, tip;
    Quat rest;
    double stiffness, damping, inertia, gravity, radius, cone, local;
};

struct Transform {
    Vec rows[3], offset;
    Vec rotate(Vec point) const { return {rows[0].dot(point), rows[1].dot(point), rows[2].dot(point)}; }
    Vec apply(Vec point) const { return rotate(point)+offset; }
};

struct Capsule {
    Vec start, end;
    double radius;
};

struct Link { double first, second, length; };

struct State {
    Vec goal, lastGoal, velocity, position, oldPosition, direction, pivot;
    Vec priorLocal, previousTarget, drive;
    Quat swing;
    double length, decay, coneCos, localCos, maxChange;
};

Vec within(Vec target, Vec reference, double cosine) {
    double alignment = reference.dot(target);
    if (alignment >= cosine) return target;
    Vec lateral = target - reference*alignment;
    if (lateral.dot(lateral) < 1.e-14) return reference;
    return reference*cosine + lateral.unit()*std::sqrt(1-cosine*cosine);
}

Vec collide(Vec position, const Capsule& body, double radius) {
    Vec axis = body.end-body.start;
    Vec delta = position-body.start;
    double along = std::clamp(delta.dot(axis)/std::max(axis.dot(axis), 1.e-10), 0., 1.);
    Vec gap = delta-axis*along;
    if (gap.dot(gap) >= radius*radius) return position;
    return position+(gap.unit()*radius-gap)*.82;
}

template<class Type> std::vector<Type> readItems(int count) {
    std::vector<Type> items(count);
    if (std::fread(items.data(), sizeof(Type), count, stdin) != size_t(count)) std::exit(2);
    return items;
}

int main(int argc, char** argv) {
    const bool fabric=argc==2 && std::strcmp(argv[1],"--v15")==0;
    const bool tenth=fabric || (argc==2 && std::strcmp(argv[1],"--v10")==0);
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    const auto header = readItems<int>(5);
    const int frames=header[0], count=header[1], anchors=header[2], bodies=header[3];
    const double fps=readItems<double>(1)[0];
    const Vec gravity=readItems<Vec>(1)[0];
    const auto joints=readItems<Joint>(count);
    const auto links=readItems<Link>(header[4]);
    const auto radii=readItems<double>(count*bodies);
    const auto transforms=readItems<Transform>(frames*anchors);
    const auto capsules=readItems<Capsule>(frames*bodies);
    const auto lift=tenth ? readItems<Vec>(count) : std::vector<Vec>{};
    const int steps=std::max(1, int(std::ceil((fabric ? 180. : 120.)/fps)));
    const int passes=fabric ? 4 : 3;
    const double interval=1./(steps*fps);
    const double response=1.-std::exp(-interval*42.);
    const double relaxation=tenth ? std::exp(-interval*2.) : .72;
    std::vector<State> states(count);
    std::vector<double> multipliers(links.size());
    std::vector<double> mobility(count);
    std::vector<double> compliance(links.size());
    std::vector<Capsule> contacts(bodies);
    std::vector<float> output(count*4);
    for (int index=0; index<count; ++index) {
        const auto& joint=joints[index];
        auto& state=states[index];
        const auto& anchor=transforms[int(joint.anchor)];
        state.position=state.lastGoal=state.goal=anchor.apply(joint.tip);
        state.length=(joint.tip-joint.head).length();
        state.priorLocal=(joint.tip-joint.head).unit();
        state.maxChange=interval*std::clamp(1.3+state.length*35., 1.8, 5.5);
        if (tenth) state.maxChange=interval*std::clamp(1.7+joint.local*8., 2., 5.8);
        state.decay=std::exp(-joint.damping*interval);
        state.coneCos=std::cos(joint.cone);
        state.localCos=std::cos(joint.local);
        mobility[index]=std::clamp(170./joint.stiffness, .18, 1.);
    }
    if (fabric) {
        for (size_t index=0; index<links.size(); ++index) {
            const auto& link=links[index];
            const auto& left=joints[int(link.first)];
            const auto& right=joints[int(link.second)];
            bool diagonal=std::abs(left.stiffness-right.stiffness)>1.e-5;
            compliance[index]=(diagonal ? .00018 : .000042)/(interval*interval);
        }
    }
    for (int frame=-int(fps*.5); frame<frames; ++frame) {
        int current=std::max(0,frame), previous=std::max(0,frame-1);
        int before=std::max(0,frame-2);
        for (int step=1; step<=steps; ++step) {
            double fraction=double(step)/steps;
            for (int body=0; body<bodies; ++body) {
                const auto& prior=capsules[previous*bodies+body];
                const auto& next=capsules[current*bodies+body];
                contacts[body]={prior.start+(next.start-prior.start)*fraction,
                                prior.end+(next.end-prior.end)*fraction, next.radius};
            }
            for (int index=0; index<count; ++index) {
                const auto& joint=joints[index];
                auto& state=states[index];
                int anchor=int(joint.anchor);
                const auto& prior=transforms[previous*anchors+anchor];
                const auto& next=transforms[current*anchors+anchor];
                Vec last=prior.apply(joint.tip), goal=next.apply(joint.tip);
                Vec acceleration=(goal-last*2+transforms[before*anchors+anchor].apply(joint.tip))*(fps*fps);
                Vec displacement=state.position-state.goal;
                state.lastGoal=state.goal;
                state.goal=last+(goal-last)*fraction;
                Vec pivot=prior.apply(joint.head);
                state.pivot=pivot+(next.apply(joint.head)-pivot)*fraction;
                state.direction=(state.goal-state.pivot).unit();
                Vec oldDirection=prior.rotate(state.priorLocal);
                state.previousTarget=(oldDirection+(next.rotate(state.priorLocal)-oldDirection)*fraction).unit();
                state.oldPosition=state.position;
                Vec force=gravity*joint.gravity-acceleration.capped(70)*joint.inertia-displacement*joint.stiffness;
                if (tenth) {
                    Vec speed=(goal-last)*fps;
                    Vec drive=(current>1 ? acceleration : Vec{})+speed.capped(3.)*2.8;
                    state.drive=state.drive+(drive.capped(32.)-state.drive)*response;
                    force=gravity*joint.gravity-state.drive*joint.inertia-displacement*joint.stiffness;
                    force=force+next.rotate(lift[index])*std::clamp(-state.drive.z, 0., 11.);
                }
                state.velocity=state.velocity*state.decay+force*interval;
                state.position=state.goal+displacement+state.velocity*interval;
            }
            if (fabric) std::fill(multipliers.begin(), multipliers.end(), 0.);
            for (int pass=0; pass<passes; ++pass) {
                for (size_t index=0; index<links.size(); ++index) {
                    const auto& link=links[index];
                    auto& left=states[int(link.first)];
                    auto& right=states[int(link.second)];
                    Vec delta=left.position-right.position;
                    if (fabric) {
                        double distance=delta.length();
                        if (distance<1.e-9) continue;
                        double length=std::clamp(distance, .94*link.length, 1.025*link.length);
                        double error=distance-length;
                        double first=mobility[int(link.first)], second=mobility[int(link.second)];
                        double change=(-error-compliance[index]*multipliers[index])/(first+second+compliance[index]);
                        multipliers[index]+=change;
                        Vec correction=delta*(change/distance);
                        left.position=left.position+correction*first;
                        right.position=right.position-correction*second;
                        continue;
                    }
                    Vec correction=(delta-delta.unit()*link.length)*.20;
                    left.position=left.position-correction;
                    right.position=right.position+correction;
                }
                for (int index=0; index<count; ++index) {
                    const auto& joint=joints[index];
                    auto& state=states[index];
                    int parent=int(joint.parent);
                    Vec pivot=state.pivot;
                    Quat inherited;
                    if (parent>=0) {
                        auto& base=states[parent];
                        inherited=base.swing;
                        pivot=base.position+inherited.rotate(pivot-base.goal);
                    }
                    if (joint.radius>0) {
                        for (int body=0; body<bodies; ++body) {
                            double radius=radii[index*bodies+body];
                            if (radius>0) state.position=collide(state.position,contacts[body],radius);
                        }
                        state.position.z=std::max(state.position.z,joint.radius);
                    }
                    Vec delta=state.position-pivot;
                    Vec target=within(delta.unit(),state.direction,state.coneCos);
                    Vec reference=inherited.rotate(state.direction);
                    target=within(target,reference,state.localCos);
                    Vec relative=inherited.inverse().rotate(target);
                    Vec change=(relative-state.previousTarget)*relaxation;
                    relative=(state.previousTarget+change.capped(state.maxChange)).unit();
                    target=inherited.rotate(relative);
                    Vec projected=pivot+target*state.length;
                    if (pass+1<passes && parent>=0) {
                        Vec reaction=(state.position-projected)*.28;
                        states[parent].position=states[parent].position+reaction;
                        projected=projected+reaction;
                    }
                    state.position=projected;
                    Quat rotation=Quat{1.+reference.dot(target),reference.cross(target)}.normalized();
                    state.swing=rotation*inherited;
                    if (pass+1==passes) {
                        const auto& prior=transforms[previous*anchors+int(joint.anchor)];
                        const auto& rest=transforms[current*anchors+int(joint.anchor)];
                        Vec localTarget=rest.rows[0]*relative.x+rest.rows[1]*relative.y+rest.rows[2]*relative.z;
                        Vec oldTarget=prior.rows[0]*relative.x+prior.rows[1]*relative.y+prior.rows[2]*relative.z;
                        state.priorLocal=(oldTarget+(localTarget-oldTarget)*fraction).unit();
                        Vec shift=(state.position-state.oldPosition)-(state.goal-state.lastGoal);
                        state.velocity=(shift*(1./interval)).capped(4.5);
                        if (step==steps && frame>=0) {
                            Vec axis=inherited.inverse().rotate(rotation.axis);
                            Vec local=rest.rows[0]*axis.x+rest.rows[1]*axis.y+rest.rows[2]*axis.z;
                            local=joint.rest.inverse().rotate(local);
                            output[4*index]=float(rotation.scalar);
                            output[4*index+1]=float(local.x);
                            output[4*index+2]=float(local.y);
                            output[4*index+3]=float(local.z);
                        }
                    }
                }
            }
        }
        if (frame>=0 && std::fwrite(output.data(),sizeof(float),output.size(),stdout)!=output.size()) return 3;
    }
}
