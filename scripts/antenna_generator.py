import argparse
import math
import sys

# Cell material codes (see docs/INPUT_FORMAT.md / src/io/file_handler.cpp):
#   1 = PEC along that axis (1/Er -> 0, kills that E-component)
#   2 = dielectric material 1 (1/Er -> 1/Er1)
#   3 = dielectric material 2 (1/Er -> 1/Er2)
#   0 = free space / plasma (1/Er -> 1)
# A thin wire only carries current along its own axis, so the PEC code is
# set only in that direction and the transverse components stay free space
# (z-dipole cell -> "0 0 1", x-dipole -> "1 0 0", y-dipole -> "0 1 0").
METAL = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}

# A plate (patch / ground plane) is perpendicular to its normal axis, so BOTH
# tangential E-components must be killed while the normal one stays free
# (z-normal plate -> "1 1 0", x-normal plate -> "0 1 1", y-normal -> "1 0 1").
PLATE = {"x": (0, 1, 1), "y": (1, 0, 1), "z": (1, 1, 0)}

# Feed source field component follows the antenna axis (1=Ex, 2=Ey, 3=Ez).
FIELD_AXIS = {"x": 1, "y": 2, "z": 3}


class Config:
    """Simulation configuration"""

    def __init__(self, sx, sy, sz, dx, dy, dz):
        self.sx, self.sy, self.sz = sx, sy, sz
        self.dx, self.dy, self.dz = dx, dy, dz

        self.sources = [] # (x, y, z, field, type, param)
        self.er1 = 1.0
        self.er2 = 1.0
        self.cells = [] # (x, y, z, erx, ery, erz)
        self.output = {
            "iter": 10,
            "flags": (1,1,0,0,0,0), # E, B, Ue, Ne, Ui, Ni
            "lower": (1,1,1),
            "upper": (sx - 1, sy - 1, sz - 1),
        }
        self.max_iter = 640000       # FAIL_SAFE: max FDTD iterations
        self.plasma_cycles = 1000000000  # PLASMA_CYCLE: max plasma oscillations

    def to_str(self, header=""):
        """
        Generates the str to copy into a file
        """
        lines = [f"//{header}"]
        lines.append("//Grid Parameters")
        lines.append(f"{self.sx}  {self.sy}  {self.sz}")
        lines.append(f"{self.dx:.6e}  {self.dy:.6e}  {self.dz:.6e}")
        lines.append("//Fail Safe Parameters")
        lines.append(f"{self.max_iter}")
        lines.append(f"{self.plasma_cycles}")
        lines.append("//Source Parameters")
        lines.append(str(len(self.sources)))
        for x, y, z, field, stype, param in self.sources:
            lines.append(f"{x}  {y}  {z}  {field}  {stype}  {param:.6e}")
        lines.append("//Dielectric Parameters")
        lines.append(f"{self.er1:.6e}")
        lines.append(f"{self.er2:.6e}")
        lines.append("//Antenna Structure")
        lines.append(str(len(self.cells)))
        for x, y, z, erx, ery, erz in self.cells:
            lines.append(f"{x}  {y}  {z}  {erx}  {ery}  {erz}")
        lines.append("//Output Field Info")
        it, (e, b, ue, ne, ui, ni) = self.output["iter"], self.output["flags"]
        lines.append(f"{it}  {e}  {b}  {ue}  {ne}  {ui}  {ni}")
        lo, up = self.output["lower"], self.output["upper"]
        lines.append(f"{lo[0]}  {lo[1]}  {lo[2]}")
        lines.append(f"{up[0]}  {up[1]}  {up[2]}")
        return "\n".join(lines) + "\n"

    def validate(self):
        errors = []
        for name, s in (("sx", self.sx), ("sy", self.sy), ("sz", self.sz)):
            if not (10 <= s <= 2048):
                errors.append(f"Grid dimension {name}={s} outside 10-2048")
        for name, d in (("dx", self.dx), ("dy", self.dy), ("dz", self.dz)):
            if d <= 0:
                errors.append(f"Grid spacing {name}={d} must be > 0")
        if self.max_iter < 1:
            errors.append(f"FAIL_SAFE (max iterations) = {self.max_iter} must be >= 1")
        if self.plasma_cycles < 1:
            errors.append(f"PLASMA_CYCLE = {self.plasma_cycles} must be >= 1")
        if not (1 <= len(self.sources) <= 100):
            errors.append(f"Number of sources ({len(self.sources)}) outside 1-100")
        bounds = (self.sx, self.sy, self.sz)
        for i, (x, y, z, field, stype, param) in enumerate(self.sources, 1):
            for coord, b, ax in zip((x, y, z), bounds, "xyz"):
                if not (1 <= coord <= b - 1):
                    errors.append(f"Source {i} coordinate {ax}={coord} outside 1-{b-1}")
            if field not in (1, 2, 3):
                errors.append(f"Source {i} field={field} invalid (1=Ex, 2=Ey, 3=Ez)")
            if stype not in range(1, 8):
                errors.append(f"Source {i} type={stype} invalid (1-7)")
            if stype in (1, 2, 3, 7) and param <= 0:
                errors.append(f"Source {i} frequency parameter must be > 0")
        if not self.cells:
            errors.append("Antenna structure is empty (n_cells must be >= 1)")
        if len(self.cells) > 100000:
            errors.append("n_cells exceeds 100,000 limit")
        seen = set()
        for (x, y, z, _, _, _) in self.cells:
            for coord, b, ax in zip((x, y, z), bounds, "xyz"):
                if not (1 <= coord <= b - 1):
                    errors.append(f"Antenna cell at ({x},{y},{z}) out of bounds")
            key = (x, y, z)
            if key in seen:
                errors.append(f"Duplicate antenna cell at {key}")
            seen.add(key)
        lo, up = self.output["lower"], self.output["upper"]
        if any(l >= u for l, u in zip(lo, up)):
            errors.append("Output region lower corner must be < upper corner")
        return errors

def put_line(cfg, points, mat, thickness=0):

    (x0, y0, z0), (x1, y1, z1) = points

    n = max(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))

    for i in range(n + 1):
        t = 0 if n == 0 else i / n
        x = round(x0 + (x1 - x0) * t)
        y = round(y0 + (y1 - y0) * t)
        z = round(z0 + (z1 - z0) * t)
        add_cell(cfg, x, y, z, mat, thickness)

def add_cell(cfg, x, y, z, mat, thickness=0):
    if thickness == 0:
        cfg.cells.append((x, y, z, *mat))
        return
    for ox in range(-thickness, thickness + 1):
        for oy in range(-thickness, thickness + 1):
            for oz in range(-thickness, thickness + 1):
                cfg.cells.append((x + ox, y + oy, z + oz, *mat))

def dedupe(cfg):
    seen = {}
    for cell in cfg.cells:
        seen.setdefault(cell[:3], cell)
    cfg.cells = list(seen.values())

def build_dipole(cfg, length, axis, center, mat=None, thickness=0):

    c = {"x": 0, "y": 1, "z": 2}[axis]

    if mat is None:
        mat = METAL[axis]

    half = length // 2

    lo = [center[i] + (0 if i != c else -half - 1) for i in range(3)]
    hi = [center[i] + (0 if i != c else half) for i in range(3)]

    put_line(cfg, ((lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2])), mat, thickness)

    cfg.cells = [(x, y, z, *m) for (x, y, z, *m) in cfg.cells if (x, y, z) != tuple(center)]

    return center

def build_patch(cfg, length, width, axis, center, ground_length=None,
                ground_width=None, height=5, substrate=0, feed_offset=(0, 0),
                probe=True):
    """
    Probe- (or gap-) fed microstrip patch antenna over a ground plane.

    The patch is a PEC plate lying in the plane normal to `axis`, centered on
    `center` with `length` x `width` cells. The ground plane is a parallel PEC
    plate `height` cells below it; by default it spans the full transverse
    grid (a conductive BC), or `ground_length` x `ground_width` cells centered
    under the patch. The space between them can be filled with dielectric
    material 2 or 3 (`substrate`). A PEC probe wire connects the ground plane
    to one cell below the patch and the voltage source goes into that
    feed-gap cell (set probe=False for a bare voltage gap, like a coax feed
    without the pin). The feed can be inset with `feed_offset` (cells along
    the two axes transverse to `axis`).

    Returns the feed-gap cell (source position).
    """
    c = {"x": 0, "y": 1, "z": 2}[axis]
    t1, t2 = [i for i in range(3) if i != c]
    bounds = (cfg.sx, cfg.sy, cfg.sz)

    def span(size):
        lo = -(size - 1) // 2
        return lo, lo + size - 1

    patch_lo, patch_hi = list(center), list(center)
    lo, hi = span(length)
    patch_lo[t1] += lo; patch_hi[t1] += hi
    lo, hi = span(width)
    patch_lo[t2] += lo; patch_hi[t2] += hi

    ground_center = list(center)
    ground_center[c] -= height
    ground_lo, ground_hi = list(ground_center), list(ground_center)
    if ground_length is None:
        ground_lo[t1], ground_hi[t1] = 1, bounds[t1] - 2
    else:
        lo, hi = span(ground_length)
        ground_lo[t1] += lo; ground_hi[t1] += hi
    if ground_width is None:
        ground_lo[t2], ground_hi[t2] = 1, bounds[t2] - 2
    else:
        lo, hi = span(ground_width)
        ground_lo[t2] += lo; ground_hi[t2] += hi

    occupied = set()

    def emit(plate_lo, plate_hi, mat):
        cells = []
        for x in range(plate_lo[0], plate_hi[0] + 1):
            for y in range(plate_lo[1], plate_hi[1] + 1):
                for z in range(plate_lo[2], plate_hi[2] + 1):
                    p = (x, y, z)
                    if p in occupied:
                        continue
                    occupied.add(p)
                    cells.append((x, y, z, *mat))
        cfg.cells.extend(cells)

    emit(ground_lo, ground_hi, PLATE[axis])
    emit(patch_lo, patch_hi, PLATE[axis])

    feed = list(center)
    feed[t1] += feed_offset[0]
    feed[t2] += feed_offset[1]
    feed[c] -= 1  # feed-gap cell between probe top / ground and patch underside

    if probe and height > 2:
        probe_lo, probe_hi = list(feed), list(feed)
        probe_lo[c] = ground_center[c] + 1
        probe_hi[c] = center[c] - 2
        emit(probe_lo, probe_hi, METAL[axis])

    if substrate in (2, 3):
        sub_lo, sub_hi = list(ground_lo), list(ground_hi)
        sub_lo[c] = ground_center[c] + 1
        sub_hi[c] = center[c] - 1
        emit(sub_lo, sub_hi, (substrate, substrate, substrate))

    return tuple(feed)

def main():
    ap = argparse.ArgumentParser(description="Generate PF-FDTD .str input files.")
    ap.add_argument("antenna", choices=["dipole", "patch"], default="dipole")
    ap.add_argument("-o", "--output", default=None, help="output .str filename")
    ap.add_argument("--nx", type=int, default=100)
    ap.add_argument("--ny", type=int, default=100)
    ap.add_argument("--nz", type=int, default=100)
    ap.add_argument("--dx", type=float, default=1.0e-3)
    ap.add_argument("--dy", type=float, default=1.0e-3)
    ap.add_argument("--dz", type=float, default=1.0e-3)

    # Source parameters (defaults: 10 MHz sine on the feed axis at the feed gap)
    ap.add_argument("--src-pos", default=None, help="source x,y,z (grid coords)")
    ap.add_argument("--src-field", type=int, default=None, choices=[1, 2, 3],
                    help="1=Ex, 2=Ey, 3=Ez (defaults to the antenna axis)")
    ap.add_argument("--src-type", type=int, default=1, choices=range(1, 8), help="1 sin, 2 pulse, 3 raised-cos, 4 gauss, 5 gauss-deriv, 6 DC, 7 sinc")
    ap.add_argument("--src-param", type=float, default=1.0e7)
    ap.add_argument("--er1", type=float, default=1.0)
    ap.add_argument("--er2", type=float, default=1.0)
    ap.add_argument("--max-iter", type=int, default=640000, help="FAIL_SAFE: max FDTD iterations (run length cap)")
    ap.add_argument("--plasma-cycles", type=int, default=30, help="PLASMA_CYCLE: max plasma oscillations (second run-length cap; effectively disabled in free space)")
    ap.add_argument("--output-region", default=None, help="7 values: iter E B Ue Ne Ui Ni lower(3) upper(3); or use --iter and --region")
    ap.add_argument("--iter", type=int, default=10, help="iterations between outputs")
    ap.add_argument("--flags", default="1 1 0 0 0 0", help="E B Ue Ne Ui Ni flags")
    ap.add_argument("--region", default=None, help="lower3 upper3, e.g. '1,1,1 63,63,63' or '30,30,30 34,34,34'")

    # Antenna geometry
    ap.add_argument("--length", type=int, default=20, help="elements in cells (dipole/monopole)")
    ap.add_argument("--axis", default="z", choices=["x", "y", "z"])
    ap.add_argument("--cx", type=int, default=None, help="center x (defaults to grid center)")
    ap.add_argument("--cy", type=int, default=None)
    ap.add_argument("--cz", type=int, default=None)
    ap.add_argument("--thickness", type=int, default=0, help="wire/line cross-section half-thickness")

    # Patch antenna geometry
    ap.add_argument("--patch-lx", type=int, default=40, help="patch extent along the 1st axis transverse to --axis (x when --axis=z)")
    ap.add_argument("--patch-ly", type=int, default=40, help="patch extent along the 2nd axis transverse to --axis (y when --axis=z)")
    ap.add_argument("--ground-lx", type=int, default=None, help="ground plane extent along the 1st transverse axis (default: full grid)")
    ap.add_argument("--ground-ly", type=int, default=None, help="ground plane extent along the 2nd transverse axis (default: full grid)")
    ap.add_argument("--height", type=int, default=5, help="cells between ground plane and patch (substrate thickness)")
    ap.add_argument("--substrate", type=int, default=0, choices=[0, 2, 3], help="dielectric filling between ground plane and patch (0 none, 2=mat1 with er1, 3=mat2 with er2)")
    ap.add_argument("--no-probe", action="store_true", help="omit the PEC feed probe; keep only the voltage gap cell under the patch")
    ap.add_argument("--feed-offset", default="0,0", help="feed inset 'ox,oy' in cells along the transverse axes")

    args = ap.parse_args()

    cfg = Config(args.nx, args.ny, args.nz, args.dx, args.dy, args.dz)
    cfg.er1, cfg.er2 = args.er1, args.er2
    cfg.max_iter, cfg.plasma_cycles = args.max_iter, args.plasma_cycles

    center = [
        args.cx if args.cx is not None else args.nx // 2,
        args.cy if args.cy is not None else args.ny // 2,
        args.cz if args.cz is not None else args.nz // 2,
    ]

    # --- build antenna ---
    if args.antenna == "dipole":
        feed = build_dipole(cfg, args.length, args.axis, center, thickness=args.thickness)
    elif args.antenna == "patch":
        if args.height < 2:
            ap.error("--height must be >= 2 so a feed-gap cell exists between ground plane and patch")
        if min(args.patch_lx, args.patch_ly) < 1:
            ap.error("--patch-lx/--patch-ly must be >= 1")
        if (args.ground_lx is not None and args.ground_lx < args.patch_lx) or \
           (args.ground_ly is not None and args.ground_ly < args.patch_ly):
            ap.error("ground plane must be at least as large as the patch")
        try:
            off = tuple(int(v) for v in args.feed_offset.split(","))
            if len(off) != 2:
                raise ValueError
        except ValueError:
            ap.error("--feed-offset format: 'ox,oy' (cells along the axes transverse to --axis)")
        feed = build_patch(cfg, args.patch_lx, args.patch_ly, args.axis, center,
                           ground_length=args.ground_lx, ground_width=args.ground_ly,
                           height=args.height, substrate=args.substrate,
                           feed_offset=off, probe=not args.no_probe)

    # --- source at feed ---
    if args.src_pos:
        sx, sy, sz = [int(v) for v in args.src_pos.split(",")]
    else:
        sx, sy, sz = feed
    src_field = args.src_field if args.src_field is not None else FIELD_AXIS[args.axis]
    cfg.sources.append((sx, sy, sz, src_field, args.src_type, args.src_param))

    # --- output config ---
    cfg.output["iter"] = args.iter
    cfg.output["flags"] = tuple(int(v) for v in args.flags.split())
    if args.region:
        try:
            lo, up = [tuple(int(v) for v in part.split(",")) for part in args.region.split()]
            cfg.output["lower"], cfg.output["upper"] = lo, up
        except ValueError:
            ap.error("--region format: 'lower_x,lower_y,lower_z upper_x,upper_y,upper_z'")

        # --- validate and write ---
    errors = cfg.validate()
    if errors:
        for e in errors:
            print("ERROR: " + e, file=sys.stderr)
        sys.exit(1)

    text = cfg.to_str(header=f"PF-FDTD input: {args.antenna} antenna")
    if args.output:
        with open(args.output, "w") as f:
            f.write(text)
        print(f"Wrote {args.output} ({len(cfg.cells)} cells)")
    else:
        sys.stdout.write(text)

if __name__ == "__main__":
    main()