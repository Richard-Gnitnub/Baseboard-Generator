"""Independent V27 measurements for Richard's approved former, Review 05.

Use the installed shapes in a recomputed document. Board coordinates are centred,
north positive Y, lower frame face Z=0. The 900 by 600 test envelope, 12 mm ply,
150 mm triangles, locked collar datums and hardware sizes come from the approved
drawings and V17–V26 records, never from the candidate's feature dimensions.
"""

from collections import defaultdict
import itertools
import math

import FreeCAD as App
import Part

V = App.Vector
EPS = 1e-6
SIDES = ("SideSouth", "SideNorth")
ENDS = ("EndWest", "EndEast")
CORNERS = ("SW", "SE", "NE", "NW")
SCREW_LOSS = math.pi * (4 * 10 + (4**2 + 4 * 2 + 2**2) * 2 / 3)
UP = V(0, 0, 1)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def close(a, b):
    return len(a) == len(b) and all(abs(x - y) <= EPS for x, y in zip(a, b))


def only_solid(shape, name):
    require(shape is not None and not shape.isNull() and len(shape.Solids) == 1, "missing or split " + name)


def bounds(box):
    return (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)


def rectangle(faces, point, size, name):
    """One rectangular bearing face, including its actual area and centre."""
    area = math.prod(v for v in size if v)
    found = 0
    for face in faces:
        box = face.BoundBox
        if (box.Center - point).Length <= EPS and close(
            (box.XLength, box.YLength, box.ZLength, face.Area), (*size, area)
        ):
            found += 1
    require(found == 1, name)


def measure_screws(faces, sites, name):
    """Match mouth, throat and 10 mm straight wall of every entry cutter."""
    cones = [f for f in faces if f.Surface.TypeId == "Part::GeomCone"]
    shafts = [f for f in faces if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 2) <= EPS]
    require(len(cones) == len(shafts) == len(sites), "screw count " + name)
    for p, n in sites:
        cone = min(cones, key=lambda f: (f.BoundBox.Center - p).Length)
        cones.remove(cone)
        circles = sorted(
            (e.Curve for e in cone.Edges if e.Curve.TypeId == "Part::GeomCircle"), key=lambda c: c.Radius
        )
        require(len(circles) == 2, "incomplete countersink " + name)
        throat, rim = circles
        shaft = min(shafts, key=lambda f: (f.BoundBox.Center - p).Length)
        shafts.remove(shaft)
        require(
            (rim.Location - p).Length <= EPS
            and (throat.Location - p - n * 2).Length <= EPS
            and (shaft.BoundBox.Center - p - n * 7).Length <= EPS,
            "screw axis " + name,
        )
        require(
            close(
                (rim.Radius, throat.Radius, cone.Area, shaft.Area, abs(shaft.Surface.Axis.dot(n))),
                (4, 2, 12 * math.sqrt(2) * math.pi, 40 * math.pi, 1),
            ),
            "screw profile " + name,
        )


def measure_pilots(faces, sites, name, diameter=2):
    holes = [f for f in faces if f.Surface.TypeId == "Part::GeomCylinder" and f.Surface.Radius < 1.75]
    require(len(holes) == len(sites), "pilot count " + name)
    for p, direction, depth in sites:
        centre = p + direction * (depth / 2)
        hole = min(holes, key=lambda f: (f.BoundBox.Center - centre).Length)
        holes.remove(hole)
        require(
            (hole.BoundBox.Center - centre).Length <= EPS
            and close(
                (2 * hole.Surface.Radius, hole.Area, abs(hole.Surface.Axis.dot(direction))),
                (diameter, math.pi * diameter * depth, 1),
            ),
            "pilot geometry " + name,
        )


def pilots(height):
    # Independent V22 Solid offsets. The two rows swap at the opposite corners.
    result = defaultdict(list)
    for corner in CORNERS:
        sx, sy = (-1 if "W" in corner else 1), (-1 if "S" in corner else 1)
        z = height - 12
        u, v = (63, 62) if sx == sy else (62, 63)

        def add(name, x, y, h, direction, depth):
            point = V(sx * (438 - x), sy * (288 - y), h)
            result[name].append((point, direction, 8))
            result["Collar" + corner].append((point, -direction, depth))

        for t in (20, 35, 50):
            add("former", u, t, z, UP, 10)
            add("former", t, v, z, UP, 10)
        for dz in (30, 60, 90):
            add(SIDES[int(sy > 0)], 61, 0, z - dz, V(0, sy, 0), 5)
            add(ENDS[int(sx > 0)], 0, 61, z - dz, V(sx, 0, 0), 5)
    return result


def check_former(shape, xs, ys, height, band):
    only_solid(shape, "former")
    require(close(bounds(shape.BoundBox), (-450, -300, height - 12, 450, 300, height)), "former envelope")
    faces = shape.Faces
    flats = [f for f in faces if f.Surface.TypeId == "Part::GeomPlane"]
    sites = []
    width = height / 4
    for sign in (-1, 1):
        for x in xs:
            sites.append((V(x, sign * 294, height), -UP))
            rectangle(flats, V(x, sign * 300, height - 6), (width, 0, 12), "side finger")
        for y in ys:
            sites.append((V(sign * 444, y, height), -UP))
            rectangle(flats, V(sign * 450, y, height - 6), (0, width, 12), "end finger")
    measure_screws(faces, sites, "former")
    measure_pilots(faces, pilots(height)["former"], "former")
    # The two straight rails meet each diagonal at w and 150-w. At 75 the
    # opening becomes rectangular. Check all four inner faces independently.
    clip = max(0, 150 - 2 * band)
    for s in (-1, 1):
        rectangle(flats, V(0, s * (288 - band), height - 6), (876 - 2 * (band + clip), 0, 12), "side band")
        rectangle(flats, V(s * (438 - band), 0, height - 6), (0, 576 - 2 * (band + clip), 12), "end band")
    if clip:
        for sx, sy in itertools.product((-1, 1), repeat=2):
            mid = V(sx * 363, sy * 213, height - 6)
            require(
                sum(
                    (f.BoundBox.Center - mid).Length <= EPS and abs(f.Area - 12 * math.sqrt(2) * clip) <= EPS
                    for f in flats
                )
                == 1,
                "corner diagonal",
            )
    opening = (876 - 2 * band) * (576 - 2 * band) - 2 * clip**2
    expected = 12 * (876 * 576 - opening + len(sites) * width * 12) - len(sites) * SCREW_LOSS - 24 * math.pi * 8
    require(abs(shape.Volume - expected) <= EPS, "former material")
    return len(sites)


def panel_point(name, along, depth, z):
    """Position measured from the outside face towards the board interior."""
    sign = 1 if name in ("SideNorth", "EndEast") else -1
    return V(along, sign * (300 - depth), z) if name in SIDES else V(sign * (450 - depth), along, z)


def check_panel(shape, name, axes, height, detailed=True):
    only_solid(shape, name)
    faces = shape.Faces
    side = name in SIDES
    origin = panel_point(name, 0, 0, 0)
    normal = panel_point(name, 0, 1, 0) - origin
    points = [(x, 12 + h * height / 16) for x in axes for h in (1, 7)]
    for sign in (-1, 1):
        if side:
            points.append((sign * 444, height / 2))
        else:
            points.extend((sign * 294, z) for z in (30, height - 30))
    measure_screws(faces, [(panel_point(name, x, 0, z), normal) for x, z in points], name)
    measure_pilots(faces, pilots(height)[name], name)
    # Exact horizontal seat floors. A legacy seat joined to a new seat adds
    # 25 mm to this floor and leaves a gap beside the finger.
    floors = [
        f
        for f in faces
        if f.Surface.TypeId == "Part::GeomPlane"
        and f.BoundBox.ZLength <= EPS
        and abs(f.BoundBox.ZMin - height + 12) <= EPS
    ]
    width = height / 4
    size = (width, 12, 0) if side else (12, width, 0)
    require(len(floors) == len(axes), "panel seat count " + name)
    for x in axes:
        rectangle(floors, panel_point(name, x, 6, height - 12), size, "panel seat " + name)
    if detailed:
        # Limit each slab to the inside corners to avoid the panel joints.
        # Top volume includes *only* the new seat voids. The bottom is intact.
        length = 876 if side else 576
        size = (length, 12, 12) if side else (12, length, 12)
        for z, void in ((0, 0), (height - 12, len(axes) * width)):
            slab = Part.makeBox(*size, panel_point(name, 0, 6, z + 6) - V(*size) * 0.5)
            require(abs(shape.common(slab).Volume - (length - void) * 144) <= EPS, "panel edge " + name)
    return len(points)


def plate_centres(xs, ys, height, plates):
    if not plates:
        return set()
    # Preserve V25's corner and cable exclusions even with the separate braces out.
    gap = math.hypot(max(0, 288 - max(ys) - 74 - 1.75), max(0, 12 + height / 4 - 30)) - 15
    return {
        (x, y)
        for x, y in itertools.product(xs, ys)
        if 438 - abs(x) + 288 - abs(y) > 150 + 80 + EPS and (abs(y) != max(ys) or gap >= 14.36 - EPS)
    }


def check_member(shape, cross, station, crossings, plated, height, band, full):
    """Account for every cut independently by the projected stock area."""
    half = 288 if cross else 438
    inset = (438 if cross else 288) - abs(station)
    run = max(band, 150 - inset + 6) if full else 0
    low, high = (0, height) if full else (12, 12 + height / 2)
    depth = high - low
    name = ("crossmember " if cross else "beam ") + str(round(station, 6))

    def point(d, z):
        return V(station, d, z) if cross else V(d, station, z)

    def size(span, h):
        return (12, span, h) if cross else (span, 12, h)

    bb = shape.BoundBox
    require(
        close((bb.XLength, bb.YLength, bb.ZMin, bb.ZMax), (*size(2 * half + 24, depth)[:2], low, high))
        and (bb.Center - point(0, (low + high) / 2)).Length <= EPS,
        "member position " + name,
    )
    faces = shape.Faces
    flats = [f for f in faces if f.Surface.TypeId == "Part::GeomPlane"]
    for sign in (-1, 1):
        rectangle(flats, point(sign * (half + 12), 12 + height / 4), size(0, height / 4), "end tab " + name)
        if full:
            rectangle(flats, point(sign * (half - run / 2), height - 12), size(run, 0), "upper rebate " + name)
    cuts = 2 * run * 12
    for d in crossings:
        joint = (station, d) if cross else (d, station)
        keyed = full and joint in plated
        # At a plated crossing the lap and underside rebate overlap on the
        # crossmember. The remaining lap is (H-12)/2 for both families.
        cuts += 12.2 * ((depth - 12) / 2 if keyed else depth / 2)
        if keyed:
            cuts += (140 - 2 * 16) * 12
        lap = low + (depth + 12 * keyed) / 2
        rectangle(flats, point(d, lap), size(12.2, 0), "half-lap " + name)
    curves = [f for f in faces if f.Surface.TypeId != "Part::GeomPlane"]
    require(len(curves) == (2 if cross else 0), "unexpected member drilling " + name)
    if cross:
        cuts += 2 * math.pi * 15**2
        for sign in (-1, 1):
            centre = point(sign * 238, 12 + height / 4)
            require(
                any(
                    f.Surface.TypeId == "Part::GeomCylinder"
                    and (f.BoundBox.Center - centre).Length <= EPS
                    and close((f.Surface.Radius, f.Area), (15, 360 * math.pi))
                    for f in curves
                ),
                "cable opening " + name,
            )
    # No former fixing and no old bottom corner seat may remove any material.
    volume = 12 * (2 * half * depth + 2 * 12 * height / 4 - cuts)
    require(abs(shape.Volume - volume) <= EPS, "member material " + name)


def bearing(first, second, axis, pos):
    def planes(shape):
        for face in shape.Faces:
            if face.Surface.TypeId == "Part::GeomPlane":
                box = face.BoundBox
                if abs(box.Center[axis] - pos) <= EPS and (box.XLength, box.YLength, box.ZLength)[axis] <= EPS:
                    yield face

    return sum(
        a.common(b).Area
        for a, b in itertools.product(planes(first), planes(second))
        if a.BoundBox.intersect(b.BoundBox)
    )


def inspect_corners(doc, ring, walls, height, detailed):
    holes = pilots(height)
    extra = []
    for corner in CORNERS:
        post, base = (get_shape(doc, kind + corner) for kind in ("Leg", "Collar"))
        only_solid(post, "leg " + corner)
        only_solid(base, "collar " + corner)
        extra.extend([post, base])
        z = height - 12
        require(
            close((post.BoundBox.ZMin, post.BoundBox.ZMax, base.BoundBox.ZMax), (z - 200, z, z)),
            "leg or collar height " + corner,
        )
        measure_pilots(base.Faces, holes["Collar" + corner], "collar " + corner, 3.2)
        if detailed:
            sx, sy = int("E" in corner), int("N" in corner)
            areas = (
                bearing(base, ring, 2, z),
                bearing(post, ring, 2, z),
                bearing(base, walls[ENDS[sx]], 0, (2 * sx - 1) * 438),
                bearing(base, walls[SIDES[sy]], 1, (2 * sy - 1) * 288),
            )
            require(
                close(areas, (3235.70513684086, 704.4859430234458, 3253.87256842043, 3253.87256842043)),
                f"corner bearing {corner} {areas}",
            )
            require(abs(post.distToShape(base)[0] - 0.093266919) <= EPS, "leg clearance " + corner)
    return extra


def check_plates(doc, plated, ys, full):
    obj = doc.getObject("Diamonds")
    require(obj is not None, "diamond group")
    shape = getattr(obj, "Shape", None)
    stock = [] if shape is None or shape.isNull() else list(shape.Solids)
    require(len(stock) == len(plated), "plate count")
    slot_area = 16.2 * 12.2 + 4 * 2.5**2 * (math.pi / 2 - 1)
    target = 12 * (2 * 80**2 - 400 - 4 * slot_area * full) - 4 * SCREW_LOSS
    for x, y in plated:
        centre = V(x, y, 6)
        matches = [s for s in stock if (s.BoundBox.Center - centre).Length <= EPS]
        require(len(matches) == 1 and abs(matches[0].Volume - target) <= EPS, "diamond position or material")
        screw_y = 24 if y in (ys[0], ys[-1]) else 44
        sites = [(V(x + u, y + v, 0), UP) for u, v in ((44, 0), (-44, 0), (0, screw_y), (0, -screw_y))]
        measure_screws(matches[0].Faces, sites, "diamond")
    return stock


def gauges(walls, grid, xs, ys, height, plated):
    """Check each nominal shank inside its intended panel or member."""
    groups = defaultdict(list)

    def probe(receiver, p, n):
        groups[receiver].append(Part.makeCylinder(1.75, 18, p + n * 12, n))

    for i, sign in enumerate((-1, 1)):
        for x in xs:
            probe(SIDES[i], V(x, 294 * sign, height), -UP)
            for z in (12 + height / 16, 12 + 7 * height / 16):
                probe(("Cross", x), V(x, 300 * sign, z), V(0, -sign, 0))
        for y in ys:
            probe(ENDS[i], V(444 * sign, y, height), -UP)
            for z in (12 + height / 16, 12 + 7 * height / 16):
                probe(("Long", y), V(450 * sign, y, z), V(-sign, 0, 0))
        for j, other in enumerate((-1, 1)):
            probe(ENDS[i], V(sign * 444, other * 300, height / 2), V(0, -other, 0))
            for z in (30, height - 30):
                probe(SIDES[j], V(sign * 450, other * 294, z), V(-sign, 0, 0))
        for x, y in plated:
            probe(("Long", y), V(x + sign * 44, y, 0), UP)
            offset = 24 if y in (ys[0], ys[-1]) else 44
            probe(("Cross", x), V(x, y + sign * offset, 0), UP)
    stock = {**walls, **grid}
    require(set(groups) == set(stock), "receiver inventory")
    for key, probes in groups.items():
        tool = Part.makeCompound(probes)
        require(abs(stock[key].common(tool).Volume - tool.Volume) <= EPS, "screw receiver " + str(key))
    return sum(map(len, groups.values()))


def get_shape(doc, name):
    obj = doc.getObject(name)
    shape = getattr(obj, "Shape", None)
    require(shape is not None and not shape.isNull() and len(shape.Solids), "missing " + name)
    return shape


def inventory(shape, required, name):
    # Match every installed solid once, including its location and mass.
    unmatched = list(shape.Solids)
    require(len(unmatched) == len(required), name + " inventory")
    for solid in required:
        target = bounds(solid.BoundBox)
        matches = [
            i
            for i, item in enumerate(unmatched)
            if close(bounds(item.BoundBox), target) and abs(item.Volume - solid.Volume) <= EPS
        ]
        require(len(matches) == 1, name + " missing or duplicate component")
        unmatched.pop(matches[0])


def no_interference(solids):
    pairs = 0
    boxes = [(s, bounds(s.BoundBox)) for s in solids]
    for (first, a), (second, b) in itertools.combinations(boxes, 2):
        if all(min(a[i + 3], b[i + 3]) > max(a[i], b[i]) for i in range(3)):
            pairs += 1
            require(abs(first.common(second).Volume) <= EPS, f"interference {a} {b}")
    return pairs


def inspect_board(
    doc, full=True, band=20, nx=4, ny=3, height=150, cross=100, longitudinal=100, plates=True, detailed=True
):
    """Inspect the installed board. Fast repeats omit booleans and report omitted metrics as null."""
    faults = [o.Name for o in doc.Objects if {"Invalid", "Touched"} & set(o.State)]
    require(not faults, "unsettled objects " + str(faults))
    for key in (
        "BoardParameters",
        "CornerBraceParameters",
        "DiamondParameters",
        "PlywoodScrewParameters",
        "FormerParameters",
        "AssemblyDimensions",
    ):
        require(doc.getObject(key) is not None, "missing " + key)
    board, settings, former = doc.BoardParameters, doc.DiamondParameters, doc.FormerParameters
    require(
        (board.CrossMemberCount, board.LongitudinalCount) == (nx, ny)
        and close(
            (
                board.Length.Value,
                board.Width.Value,
                board.FrameHeight.Value,
                board.PlywoodThickness.Value,
                board.SlotClearance.Value,
                board.CrossMemberInset.Value,
                board.LongitudinalInset.Value,
                board.BraceLegLength.Value,
            ),
            (900, 600, height, 12, 0.2, cross, longitudinal, 150),
        ),
        "board dimensions",
    )
    require(settings.FullHeight == full and settings.Enabled == plates, "diamond selection")
    require(
        doc.CornerBraceParameters.UpperBraceMode == "Former"
        and former.Installed == 1
        and former.GeometryStatus.startswith("PASS")
        and abs(former.BandWidth.Value - band) <= EPS,
        "former selection",
    )
    require(nx >= 2 and ny >= 2 and 0 < band < min(cross, longitudinal) - 6.1, "test dimensions")
    xs = [(438 - cross) * (2 * i - (nx - 1)) / (nx - 1) for i in range(nx)]
    ys = [(288 - longitudinal) * (2 * i - (ny - 1)) / (ny - 1) for i in range(ny)]
    plated = plate_centres(xs, ys, height, plates)
    ring = get_shape(doc, "PerimeterFormer")
    fingers = check_former(ring, xs, ys, height, band)
    require(fingers == former.FingerCount == former.ScrewCount == 2 * (nx + ny), "finger inventory")
    walls = {name: get_shape(doc, name) for name in SIDES + ENDS}
    screws = sum(
        check_panel(shape, name, xs if name in SIDES else ys, height, detailed) for name, shape in walls.items()
    )
    require(screws == 12 + 4 * (nx + ny), "frame screw count")
    grid = {}
    for name, prefix, stations, crossings, axis in (
        ("Crossmembers", "Cross", xs, ys, 0),
        ("Longitudinals", "Long", ys, xs, 1),
    ):
        solids = sorted(get_shape(doc, name).Solids, key=lambda shape: shape.BoundBox.Center[axis])
        require(len(solids) == len(stations), "member count " + name)
        for s, offset in zip(solids, stations):
            check_member(s, axis == 0, offset, crossings, plated, height, band, full)
            grid[(prefix, offset)] = s
    corners = inspect_corners(doc, ring, walls, height, detailed)
    diamonds = check_plates(doc, plated, ys, full)
    components = [ring, *walls.values(), *grid.values()]
    assembly = get_shape(doc, "ReinforcedAssembly")
    inventory(get_shape(doc, "FrameAssembly"), components, "frame")
    inventory(get_shape(doc, "FullAssembly"), components + corners, "full frame")
    inventory(assembly, components + corners + diamonds, "complete board")
    require(
        len(components) == doc.AssemblyDimensions.PlywoodPartCount
        and settings.TotalPlywoodParts == len(components) + len(diamonds)
        and settings.DiamondCount == len(diamonds)
        and settings.FingerCount == 4 * len(diamonds) * full,
        "part totals",
    )
    total = screws + fingers + 4 * len(diamonds)
    require(
        doc.PlywoodScrewParameters.ScrewCount == screws + fingers
        and settings.DiamondScrewCount == 4 * len(diamonds)
        and settings.TotalScrews == total,
        "screw totals",
    )
    checks = pairs = None
    if detailed:
        require(assembly.isValid(), "invalid complete assembly")
        checks = gauges(walls, grid, xs, ys, height, plated)
        require(checks == total, "screw reach inventory")
        pairs = no_interference(assembly.Solids)
        require(pairs > 0, "empty interference check")
    return dict(
        grid=[ny, nx],
        full_height=full,
        height_mm=height,
        band_mm=band,
        solids=len(assembly.Solids),
        fingers=fingers,
        former_screws=fingers,
        panel_seats=fingers,
        frame_screws=screws,
        plates=len(diamonds),
        diamond_screws=4 * len(diamonds),
        total_screws=total,
        pilots=48,
        lower_gap_mm=0 if full else height / 2 - 24,
        shank_checks=checks,
        flange_checks=4 if detailed else None,
        boolean_pairs=pairs,
        clashes=0 if detailed else None,
    )
