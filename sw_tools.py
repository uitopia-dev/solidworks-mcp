"""Register desktop tools without depending on any custom SOLIDWORKS add-in."""

import math
import os
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import Field, PositiveFloat, StrictBool

import sw_assembly as assembly
import sw_cad as cad
import sw_data as data
import sw_drawing as sheets
import sw_edit as ops
import sw_features as features
import sw_model as model
import sw_pack as pack
from sw_com import active, invoke

Unit = Literal["mm", "cm", "m", "inch", "foot"]
Length = Annotated[PositiveFloat, Field(strict=True, allow_inf_nan=False)]
Plane = Literal["Front", "Top", "Right"]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
Point = tuple[Number, Number, Number]
Result = dict[str, Any]


def register(server, run, read):
    if not os.environ.get("SW_MCP_WORKSPACE"):
        return
    cad.workspace()
    write = ToolAnnotations(readOnlyHint=False, destructiveHint=True)

    pending = set()

    def draft_key(app, doc):
        return (invoke(app, "GetProcessID"), invoke(doc, "GetType"), invoke(doc, "GetTitle"))

    def create(kind, template):
        def operation(app):
            doc = cad.new(app, kind, template)
            pending.add(draft_key(app, doc))
            return cad.describe(doc)

        return run(operation)

    def edit(fn, *, with_app=False):
        def operation(app):
            doc = active(app)
            name = invoke(doc, "GetPathName")
            if name:
                cad.path_for(name, cad.TYPES)
                if invoke(doc, "IsOpenedReadOnly"):
                    raise ValueError("Workspace editing requires a writable copy")
                return fn(app, doc) if with_app else fn(doc)
            key = draft_key(app, doc)
            if key not in pending:
                raise ValueError("Save this external draft in the workspace before editing.")
            result = fn(app, doc) if with_app else fn(doc)
            if invoke(doc, "GetPathName"):
                pending.discard(key)
            return result

        return run(operation)

    def add(fn):
        return server.tool(annotations=write)(fn)

    def query(fn):
        return server.tool(annotations=read)(fn)

    @query
    def get_solidworks_info() -> Result:
        """Get running revision, executable directory and PID."""
        return run(
            lambda app: {
                "revision": invoke(app, "RevisionNumber"),
                "directory": invoke(app, "GetExecutablePath"),
                "pid": invoke(app, "GetProcessID"),
            }
        )

    @query
    def get_sketch_status() -> Result:
        """Check whether a sketch is being edited."""
        return run(lambda app: {"editing": cad.sketch(active(app)) is not None})

    @add
    def create_new_part(template: str | None = None) -> Result:
        """Create a part using an optional workspace .prtdot."""
        return create(1, template)

    @add
    def create_new_assembly(template: str | None = None) -> Result:
        """Create an assembly using an optional workspace .asmdot."""
        return create(2, template)

    @add
    def open_document(filepath: str) -> Result:
        """Open a native document in the workspace."""
        return run(lambda app: cad.open_file(app, filepath))

    @add
    def save_document(filepath: str | None = None) -> Result:
        """Save in place, or save as a new native file within the workspace."""

        def save_checked(app, doc):
            if filepath:
                path = cad.path_for(filepath, cad.TYPES, output=True)
                if cad.conflicting_document(app, path):
                    raise ValueError("Another document has this name")
            return cad.save(doc, filepath)

        return edit(save_checked, with_app=True)

    @add
    def close_document(save: StrictBool = False) -> Result:
        """Close the active document. Reject unsaved changes unless saving first."""
        return run(lambda app: cad.close(app, save))

    @add
    def set_units(unit: Unit) -> Result:
        """Change default input units for this MCP session only."""
        cad.default_unit = unit
        return {"unit": unit}

    def scale(unit):
        return cad.SCALE[unit or cad.default_unit]

    def scaled_size(value, unit):
        result = value * scale(unit)
        if result > 10:
            raise ValueError("Size must be within 10 m")
        return result

    @add
    def create_sketch(plane: str = "Front") -> Result:
        """Start a sketch on Front, Top, Right or a named plane."""
        return edit(lambda doc: cad.start(doc, plane))

    @add
    def create_sketch_on_face(
        x: Number = 0, y: Number = 0, z: Number = 0, unit: Unit | None = None
    ) -> Result:
        """Start a sketch inside one planar face at model coordinates. Avoid boundary points."""
        point = tuple(v * scale(unit) for v in (x, y, z))
        if any(abs(v) > 10 for v in point):
            raise ValueError("Coordinates must be within 10 m")
        return edit(lambda doc: cad.start(doc, point=point))

    @add
    def close_sketch() -> Result:
        """Exit sketch editing."""
        return edit(cad.finish)

    def draw(method, unit, coords, *tail):
        values = [v * scale(unit) for v in coords]
        if any(abs(v) > 10 for v in values):
            raise ValueError("Coordinates and sizes must be within 10 m")
        return edit(lambda doc: cad.draw(doc, method, *values, *tail))

    @add
    def draw_line(
        x1: Number = 0,
        y1: Number = 0,
        x2: Number = 100,
        y2: Number = 0,
        unit: Unit | None = None,
    ) -> Result:
        """Draw a line in active sketch coordinates."""
        if (x1, y1) == (x2, y2):
            raise ValueError("Line endpoints must differ")
        return draw("CreateLine", unit, [x1, y1, 0, x2, y2, 0])

    @add
    def draw_circle(
        x: Number = 0, y: Number = 0, radius: Length = 25, unit: Unit | None = None
    ) -> Result:
        """Draw a circle by center and radius."""
        return draw("CreateCircleByRadius", unit, [x, y, 0, radius])

    @add
    def draw_rectangle(
        x1: Number = -50,
        y1: Number = -25,
        x2: Number = 50,
        y2: Number = 25,
        unit: Unit | None = None,
    ) -> Result:
        """Draw a rectangle from opposite corners."""
        if x1 == x2 or y1 == y2:
            raise ValueError("Rectangle corners must differ on both axes")
        return draw("CreateCornerRectangle", unit, [x1, y1, 0, x2, y2, 0])

    @add
    def draw_arc(
        cx: Number = 0,
        cy: Number = 0,
        radius: Length = 25,
        start_angle: Number = 0,
        end_angle: Number = 90,
        unit: Unit | None = None,
    ) -> Result:
        """Draw a counterclockwise arc. Angles in degrees from +X."""
        scaled_size(radius, unit)
        if (end_angle - start_angle) % 360 == 0:
            raise ValueError("Arc start and end angles must differ")
        coords = [cx, cy, 0]
        for angle in (start_angle, end_angle):
            r = math.radians(angle)
            coords.extend([cx + radius * math.cos(r), cy + radius * math.sin(r), 0])
        return draw("CreateArc", unit, coords, 1)

    @add
    def draw_polygon(
        cx: Number = 0,
        cy: Number = 0,
        radius: Length = 25,
        sides: Annotated[int, Field(strict=True, ge=3, le=100)] = 6,
        unit: Unit | None = None,
    ) -> Result:
        """Draw a regular polygon with a vertex on the positive X radius."""
        scaled_size(radius, unit)
        return draw("CreatePolygon", unit, [cx, cy, 0, cx + radius, cy, 0], sides, True)

    @add
    def extrude_sketch(
        depth: Length = 10,
        both_directions: StrictBool = False,
        unit: Unit | None = None,
        reverse: StrictBool = False,
    ) -> Result:
        """Boss extrude the active or selected sketch. Depth per direction."""
        return edit(
            lambda doc: cad.extrude(doc, scaled_size(depth, unit), both_directions, reverse=reverse)
        )

    @add
    def cut_extrude(
        depth: Length = 10,
        through_all: StrictBool = False,
        both_directions: StrictBool = False,
        unit: Unit | None = None,
        reverse: StrictBool = False,
    ) -> Result:
        """Cut using an active or selected sketch."""
        return edit(
            lambda doc: cad.extrude(
                doc, scaled_size(depth, unit), both_directions, True, through_all, reverse
            )
        )

    @add
    def fillet_edges(radius: Length = 2, unit: Unit | None = None) -> Result:
        """Round preselected edges."""
        return edit(lambda doc: cad.edge_finish(doc, scaled_size(radius, unit)))

    @add
    def chamfer_edges(
        distance: Length = 2,
        angle: Annotated[float, Field(strict=True, gt=0, lt=90)] = 45,
        unit: Unit | None = None,
    ) -> Result:
        """Chamfer preselected edges by distance and angle in degrees."""
        return edit(lambda doc: cad.edge_finish(doc, scaled_size(distance, unit), angle))

    @add
    def drawing_generate(
        filepath: str, template: str | None = None, pdf: StrictBool = False
    ) -> Result:
        """Create a third-angle three-view SLDDRW from a saved model. Optional PDF and .drwdot."""
        return run(lambda app: cad.drawing(app, filepath, template, pdf))

    @add
    def set_dimension(name: str, value: Number, unit: Literal["mm", "deg"]) -> Result:
        """Set a positive driving dimension in the active part configuration and rebuild."""
        return edit(lambda doc: model.set_dimension(doc, name, value, unit))

    @add
    def set_material(name: str, database: str = "solidworks materials") -> Result:
        """Apply exact local material name from a registered database stem to current part configuration."""
        return edit(lambda app, doc: model.set_material(app, doc, name, database), with_app=True)

    @add
    def export_part(filepath: str) -> Result:
        """Export the entire part to a new .step, .stp or .stl. Clears selection. Uses local export settings."""
        return edit(lambda doc: model.export(doc, filepath))

    @add
    def hole_wizard(
        x_mm: Number,
        y_mm: Number,
        z_mm: Number,
        diameter_mm: Number,
        depth_mm: Number | None = None,
    ) -> Result:
        """ISO drill hole on a planar face of one solid. Model mm. Omit depth for Through All."""
        return edit(lambda doc: model.hole(doc, (x_mm, y_mm, z_mm), diameter_mm, depth_mm))

    @add
    def export_bom(filepath: str) -> Result:
        """Write a parts-only UTF-8 CSV to a new workspace path."""
        return edit(lambda doc: assembly.export_bom(doc, filepath))

    @add
    def check_interferences() -> Result:
        """Run assembly interference detection with current settings. May change display."""
        return edit(assembly.interferences)

    @add
    def insert_component(
        filepath: str, x_mm: Number = 0, y_mm: Number = 0, z_mm: Number = 0
    ) -> Result:
        """Insert an already open workspace model near the given center in a saved assembly."""
        return edit(
            lambda app, doc: ops.insert(app, doc, filepath, (x_mm, y_mm, z_mm)), with_app=True
        )

    @add
    def replace_component(component: str, filepath: str) -> Result:
        """Replace one top-level occurrence. Save all files first. May close component windows."""
        return edit(lambda app, doc: ops.replace(app, doc, component, filepath), with_app=True)

    @add
    def position_component(
        component: str,
        origin_mm: tuple[Number, Number, Number] | None = None,
        axis: Literal["x", "y", "z"] = "z",
        angle_deg: Number = 0,
    ) -> Result:
        """Set absolute origin and/or rotate an unmated floating component about its origin along an assembly axis."""
        return edit(lambda doc: ops.position(doc, component, origin_mm, axis, angle_deg))

    @add
    def set_component_state(
        component: str, action: Literal["fix", "float", "suppress", "resolve"]
    ) -> Result:
        """Change a top-level occurrence state and rebuild."""
        return edit(lambda doc: ops.state(doc, component, action))

    @add
    def set_assembly_configuration(name: str) -> Result:
        """Switch the assembly to an existing named configuration."""
        return edit(lambda doc: ops.configure(doc, name))

    @add
    def add_plane_mate(
        first: str,
        second: str,
        plane_a: Plane,
        plane_b: Plane,
        kind: Literal["coincident", "parallel", "distance"] = "coincident",
        distance_mm: Number = 0,
    ) -> Result:
        """Mate two top-level component reference planes using closest alignment."""
        return edit(
            lambda doc: ops.add_mate(doc, first, second, plane_a, plane_b, kind, distance_mm)
        )

    @add
    def delete_mate(name: str) -> Result:
        """Delete a named coincident, parallel or distance mate. Verify the target first."""
        return edit(lambda doc: ops.remove_mate(doc, name))

    @add
    def rebuild_assembly() -> Result:
        """Rebuild a saved assembly and report top-level mate codes."""

        def rebuild(doc):
            ops.prepare(doc)
            ok = invoke(doc, "ForceRebuild3", True)
            return {"rebuilt": bool(ok), **assembly.mates(doc)}

        return edit(rebuild)

    @query
    def drawing_views() -> Result:
        """List exact view names, scales and outlines on the current workspace sheet in mm."""
        return run(lambda app: sheets.list_views(active(app)))

    if os.getenv("SW_MCP_EXPERIMENTAL_DIMENSIONS") == "1":

        @add
        def drawing_auto_dimension(view: str) -> Result:
            """Experimental baseline dimensions. Check success and inspect placement before saving."""
            return edit(lambda doc: sheets.dimensions(doc, view))

    @add
    def drawing_bom(view: str, x_mm: Number, y_mm: Number) -> Result:
        """Place a parts-only BOM in an assembly drawing. Top left anchor in sheet mm."""
        return edit(lambda doc: sheets.bom(doc, view, (x_mm, y_mm)))

    @add
    def drawing_balloons(view: str) -> Result:
        """Add automatic item balloons to an assembly view using local defaults."""
        return edit(lambda doc: sheets.balloons(doc, view))

    @add
    def drawing_section(
        view: str,
        label: str,
        start_mm: tuple[Number, Number],
        end_mm: tuple[Number, Number],
        sheet_mm: tuple[Number, Number],
    ) -> Result:
        """Create a straight section. Line in parent sketch mm, destination in sheet mm."""
        return edit(lambda doc: sheets.derived(doc, view, label, sheet_mm, (*start_mm, *end_mm)))

    @add
    def drawing_detail(
        view: str,
        label: str,
        center_mm: tuple[Number, Number],
        radius_mm: Number,
        sheet_mm: tuple[Number, Number],
        scale: Number = 2,
    ) -> Result:
        """Create a circular detail. Circle in parent sketch mm, destination in sheet mm."""
        return edit(
            lambda doc: sheets.derived(doc, view, label, sheet_mm, (*center_mm, radius_mm), scale)
        )

    @add
    def drawing_batch_pdf(files: list[str]) -> Result:
        """Export 1–30 workspace SLDDRW files beside originals. Leaves drawings open. Activate a saved workspace drawing first."""
        return run(lambda app: sheets.batch(app, files))

    @add
    def constrain_sketch(
        relation: Literal[
            "horizontal", "vertical", "parallel", "perpendicular", "tangent", "concentric"
        ],
    ) -> Result:
        """Constrain one selected sketch segment for horizontal/vertical, otherwise two."""
        return edit(lambda doc: features.constrain(doc, relation))

    @add
    def dimension_sketch(position_mm: Point) -> Result:
        """Add a dimension to one selected segment at its current value. Specify label XYZ in mm."""
        return edit(lambda app, doc: features.dimension(app, doc, position_mm), with_app=True)

    @add
    def revolve_sketch(angle_deg: Number = 360, cut: StrictBool = False) -> Result:
        """Select a closed profile sketch then a reference axis or straight edge."""
        return edit(lambda doc: features.profile(doc, "revolve", angle_deg, cut))

    @add
    def blend_sketches(kind: Literal["sweep", "loft"]) -> Result:
        """Select profile then path for a sweep, or two closed profiles for a loft."""
        return edit(lambda doc: features.profile(doc, kind, None, False))

    @add
    def pattern_feature(
        kind: Literal["linear", "circular", "mirror"],
        count: Annotated[int, Field(strict=True, ge=2, le=100)] | None = None,
        pitch_mm: Number | None = None,
    ) -> Result:
        """Select direction, axis or mirror plane first, then a seed feature. Count includes seed."""
        if (kind == "linear") != (pitch_mm is not None) or (kind == "mirror") != (count is None):
            raise ValueError(
                "Use count and pitch_mm for linear, count for circular, neither for mirror"
            )
        return edit(lambda doc: features.pattern(doc, kind, count, pitch_mm))

    @add
    def shell_part(opening_mm: Point, thickness_mm: Number) -> Result:
        """Remove a planar face containing the model XYZ point and shell inward."""
        return edit(lambda doc: features.shell(doc, opening_mm, thickness_mm))

    @add
    def suppress_feature(name: str, suppressed: StrictBool) -> Result:
        """Suppress or restore an exact top-level part feature in the active configuration."""
        return edit(lambda doc: features.suppress(doc, name, suppressed))

    @add
    def fastener_hole(
        point_mm: Point,
        style: Literal["tap", "counterbore", "countersink"],
        size: Literal["M3", "M4", "M5", "M6", "M8", "M10"],
        drill_depth_mm: Number,
    ) -> Result:
        """Blind ISO coarse tap or socket-head clearance hole. Drill depth is not thread depth."""
        return edit(
            lambda doc: features.fastener(doc, point_mm, style, int(size[1:]), drill_depth_mm)
        )

    @query
    def custom_properties(configuration: str = "") -> Result:
        """Read cached document or named configuration properties."""
        return run(lambda app: data.properties(active(app), configuration))

    @add
    def set_custom_property(
        name: str, value: str, configuration: str = "", previous: str | None = None
    ) -> Result:
        """Create text or update unlinked text only when the exact previous value is supplied."""
        return edit(lambda doc: data.change(doc, configuration, name, value, previous))

    @add
    def model_configuration(name: str, create: StrictBool = False) -> Result:
        """Activate an existing part or assembly configuration, or create and activate a new one."""
        return edit(lambda doc: data.configuration(doc, name, create))

    @query
    def document_references() -> Result:
        """List stored recursive references. No search or repair."""
        return run(lambda app: data.references(active(app)))

    @query
    def design_report(baseline: dict[str, Any] | None = None) -> Result:
        """Report feature errors and compare metadata against an earlier snapshot field."""
        return run(lambda app: data.snapshot(active(app), baseline))

    @add
    def capture_view(filepath: str) -> Result:
        """Save current model view as a new BMP in the workspace."""
        return edit(lambda doc: data.image(doc, filepath))

    @add
    def batch_convert(files: list[str], format: Literal["step", "stl", "dxf"]) -> Result:
        """Export saved parts to STEP/STL or single-sheet drawings to DXF. Leaves documents open."""
        return run(lambda app: data.convert(app, files, format))

    @add
    def pack_and_go(filepath: str) -> Result:
        """Native Pack and Go to a new ZIP. Requires local interop and unique workspace files."""
        return run(lambda app: pack.package(app, filepath))
