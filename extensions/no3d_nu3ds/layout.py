"""Pure screen geometry. None of these offsets change a measured bound."""
import math
from mathutils import Vector


def cross(a, b, c):
    u, v = b-a, c-a
    return u.x*v.y-u.y*v.x


def outline(points, gap):
    """Convex silhouette and parallel outward offset, in viewport pixels."""
    unique = {tuple(round(v, 4) for v in p): Vector(p) for p in points if p is not None}
    ordered = [unique[k] for k in sorted(unique)]
    if len(ordered) < 3:
        return [], []
    lower, upper = [], []
    for target, sequence in ((lower, ordered), (upper, reversed(ordered))):
        for p in sequence:
            while len(target) >= 2 and cross(target[-2], target[-1], p) <= 1e-5:
                target.pop()
            target.append(p)
    hull = lower[:-1]+upper[:-1]
    if len(hull) < 3:
        return [], []
    outer = []
    for i, p in enumerate(hull):
        incoming = (p-hull[i-1]).normalized()
        outgoing = (hull[(i+1) % len(hull)]-p).normalized()
        n1, n2 = Vector((incoming.y, -incoming.x)), Vector((outgoing.y, -outgoing.x))
        bisector = n1+n2
        divisor = bisector.dot(n1)
        if divisor < 1e-5:
            return [], []
        outer.append(p+bisector*(gap/divisor))
    return hull, outer


def silhouette_edges(points, edges, hull, outer):
    """Map real box axes onto the outer polygon; suppress interior corners."""
    def match(p):
        return next((i for i, q in enumerate(hull) if (p-q).length < .001), None)
    for a, b, axis in edges:
        if points[a] is None or points[b] is None:
            continue
        i, j = match(points[a]), match(points[b])
        if i is None or j is None or i == j:
            continue
        if (i+1) % len(hull) == j:
            pa, pb = outer[i], outer[j]
        elif (j+1) % len(hull) == i:
            pa, pb = outer[j], outer[i]
        else:
            continue
        delta = pb-pa
        if delta.length < 1:
            continue
        outward = Vector((delta.y, -delta.x)).normalized()
        yield a, b, axis, pa, pb, outward


def corner_ticks(outer, length):
    lines = []
    for i, p in enumerate(outer):
        for q in (outer[i-1], outer[(i+1) % len(outer)]):
            delta = q-p
            lines.extend((p, p+delta.normalized()*min(length, delta.length*.25)))
    return lines


def upright_angle(delta):
    angle = math.atan2(delta.y, delta.x)
    if angle > math.pi/2:
        angle -= math.pi
    elif angle < -math.pi/2:
        angle += math.pi
    return angle


def label_placement(pa, pb, normal, width, height, padding, aligned):
    angle = upright_angle(pb-pa) if aligned else 0.0
    tangent = Vector((math.cos(angle), math.sin(angle)))
    up = Vector((-tangent.y, tangent.x))
    # Use the actual rotated extent so horizontal text also clears sloped edges.
    extent = abs(normal.dot(tangent))*width/2+abs(normal.dot(up))*height/2
    center = (pa+pb)*.5+normal*(padding+extent)
    origin = center-tangent*(width/2)-up*(height/2)
    corners = [origin, origin+tangent*width, origin+up*height, origin+tangent*width+up*height]
    bounds = (min(p.x for p in corners), min(p.y for p in corners), max(p.x for p in corners), max(p.y for p in corners))
    return origin, angle, bounds


def fits(bounds, width, height, margin):
    return bounds[0] >= margin and bounds[1] >= margin and bounds[2] <= width-margin and bounds[3] <= height-margin


def overlaps(a, b, gap=5):
    return not (a[2]+gap < b[0] or a[0]-gap > b[2] or a[3]+gap < b[1] or a[1]-gap > b[3])


def clipped_edge_midpoint(a,b,width,height):
    """Clip homogeneous endpoints to the view before placing a native-style label."""
    start,end=0.,1.
    for axis,sign in ((0,1),(0,-1),(1,1),(1,-1),(2,1),(2,-1)):
        fa=a.w+sign*a[axis];fb=b.w+sign*b[axis]
        if fa<0 and fb<0:return None
        if fa<0:start=max(start,fa/(fa-fb))
        if fb<0:end=min(end,fa/(fa-fb))
    if start>end:return None
    mid=(a.lerp(b,start)+a.lerp(b,end))*.5
    if mid.w<=1e-6:return None
    return Vector(((mid.x/mid.w*.5+.5)*width,(mid.y/mid.w*.5+.5)*height))


def front_marker(pa, pb, back_a, back_b, width, height, padding, arrow_length, head_size):
    """Screen-sized marker inside the physical front edge, pointing toward it."""
    edge=pb-pa
    if edge.length<width+2*padding:return None
    mid=(pa+pb)*.5;back_mid=(back_a+back_b)*.5
    outward=mid-back_mid
    if outward.length<1:return None
    outward.normalize()
    normal=Vector((edge.y,-edge.x)).normalized()
    if normal.dot(outward)<0:normal=-normal
    # End-on views cannot hold an unambiguous arrow or readable label.
    if normal.dot(outward)<.15:return None
    angle=upright_angle(edge)
    tangent=Vector((math.cos(angle),math.sin(angle)));up=Vector((-tangent.y,tangent.x))
    extent=(abs(normal.dot(tangent))*width+abs(normal.dot(up))*height)/2
    distance=2*padding+arrow_length+extent/normal.dot(outward)
    if distance+extent/normal.dot(outward)>(mid-back_mid).length:return None
    center=mid-outward*distance
    origin=center-tangent*width/2-up*height/2
    corners=[origin,origin+tangent*width,origin+up*height,origin+tangent*width+up*height]
    tip=mid-outward*padding;tail=tip-outward*arrow_length
    side=Vector((-outward.y,outward.x))
    arrow=[tail,tip,tip,tip-outward*head_size+side*head_size*.6,tip,tip-outward*head_size-side*head_size*.6]
    all_points=corners+arrow
    bounds=(min(p.x for p in all_points),min(p.y for p in all_points),max(p.x for p in all_points),max(p.y for p in all_points))
    # Both skewed side boundaries must also contain the label and arrow.
    polygon=[pa,pb,back_b,back_a]
    winding=1 if cross(polygon[0],polygon[1],polygon[2])>0 else -1
    if any(winding*cross(polygon[i],polygon[(i+1)%4],p)<-1e-4 for p in all_points for i in range(4)):return None
    return dict(position=origin,angle=angle,bounds=bounds,arrow=arrow)
