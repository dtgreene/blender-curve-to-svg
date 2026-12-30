bl_info = {
    'name': 'Curve to SVG',
    'author': 'Dylan Greene',
    'version': (1, 0, 0),
    'blender': (4, 2, 0),
    'location': 'File > Export > Curves to SVG (.svg)',
    'description': 'Export the selected curves to an SVG file',
    'category': 'Import-Export',
}

import bpy
from bpy.props import FloatProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from xml.etree import ElementTree
from xml.dom import minidom
from math import copysign, inf, sqrt
from mathutils import Vector
from enum import Enum

CommandType = Enum('CommandType', ['MoveTo', 'CurveTo', 'ClosePath', 'LineTo'])

class BaseCommand:
    def scale(self, factor):
        pass

    def translate(self, offset):
        pass

    def to_d(self, precision):
        raise NotImplementedError('to_d() has not been implemented for this command.')
    

class MoveTo(BaseCommand):
    command_type = CommandType.MoveTo
    pos = None
    
    def __init__(self, pos):
        self.pos = pos
        
    def scale(self, factor):
        self.pos = self.pos * factor
    
    def translate(self, offset):
        self.pos = self.pos + offset
    
    def to_d(self, precision):
        pos = self.pos.to_tuple(precision)
        
        return f'M{pos[0]},{pos[1]}'

class LineTo(BaseCommand):
    command_type = CommandType.LineTo
    pos = None
    
    def __init__(self, pos):
        self.pos = pos
        
    def scale(self, factor):
        self.pos = self.pos * factor
    
    def translate(self, offset):
        self.pos = self.pos + offset
    
    def to_d(self, precision):
        pos = self.pos.to_tuple(precision)
        
        return f'L{pos[0]},{pos[1]}'


class CurveTo(BaseCommand):
    command_type = CommandType.CurveTo
    pos = None
    control_1 = None
    control_2 = None
    
    def __init__(self, pos, control_1, control_2):
        self.pos = pos
        self.control_1 = control_1
        self.control_2 = control_2
    
    def scale(self, factor):
        self.pos = self.pos * factor
        self.control_1 = self.control_1 * factor
        self.control_2 = self.control_2 * factor
    
    def translate(self, offset):
        self.pos = self.pos + offset
        self.control_1 = self.control_1 + offset
        self.control_2 = self.control_2 + offset
    
    def to_d(self, precision):
        pos = self.pos.to_tuple(precision)
        control_1 = self.control_1.to_tuple(precision)
        control_2 = self.control_2.to_tuple(precision)
        
        return f'C{control_1[0]},{control_1[1]} {control_2[0]},{control_2[1]} {pos[0]},{pos[1]}'

class ClosePath(BaseCommand):
    command_type = CommandType.ClosePath
    def to_d(self, precision):
        return 'Z'

class Bounds:
    min_x = inf
    max_x = -inf
    min_y = inf
    max_y = -inf
    
    def include(self, point):
        self.min_x = min(point[0], self.min_x)
        self.max_x = max(point[0], self.max_x)
        self.min_y = min(point[1], self.min_y)
        self.max_y = max(point[1], self.max_y)

def export_svg(objects, output_path, unit_scale, precision):
    """Writes the curves in objects to an SVG file at output_path"""
    svg = ElementTree.Element('svg')
    svg.set('xmlns', "http://www.w3.org/2000/svg")
    svg.set('version', "1.1")
    svg.set('stroke', '#000')
    svg.set('fill', 'none')

    all_paths = []
    
    if len(objects) == 0:
        raise ValueError('No objects selected.')
    
    for obj in objects:
        if obj.type != 'CURVE':
            continue
        
        # 2D and 3D curves both work: points are viewed from above (world XY plane) and z is dropped
        for spline in obj.data.splines:
            match spline.type:
                case 'POLY':
                    all_paths.append(convert_poly(spline, obj.matrix_world))
                case 'BEZIER':
                    all_paths.append(convert_bezier(spline, obj.matrix_world))
                case _:
                    raise ValueError('NURBS spline type is not currently supported.')

    if not all_paths:
        raise ValueError('No curves found in the selection. Convert other objects to curves first (Object > Convert > Curve).')

    # Scale all points to match the desired units
    for path in all_paths:
        for command in path:
            command.scale(unit_scale)
    
    # Calculate the bounding box for the commands
    bounds = Bounds()
    
    for path in all_paths:
        prev_pos = None
        for command in path:
            if command.command_type == CommandType.ClosePath:
                continue
            
            bounds.include(command.pos)
            
            # Curves can extend past their end points, so include their furthest points too
            if command.command_type == CommandType.CurveTo:
                for point in curve_extrema(prev_pos, command.control_1, command.control_2, command.pos):
                    bounds.include(point)
            
            prev_pos = command.pos

    input_width = bounds.max_x - bounds.min_x
    input_height = bounds.max_y - bounds.min_y
    
    # Offset the points based on the bounds minimums. This makes the points essentially start at (0, 0).
    reset_offset = Vector((-bounds.min_x, -bounds.min_y))
    # Flip the image on the y-axis
    flip_factor = Vector((1.0, -1.0))
    # After flipping, the points need to be offset by the height to bring them back into view.
    flip_offset = Vector((0.0, input_height))

    # Perform base scale and alignment
    for path in all_paths:
        for command in path:
            if command.command_type != CommandType.ClosePath:
                command.translate(reset_offset)
                command.scale(flip_factor)
                command.translate(flip_offset)
    
    # Accumulate path data
    for path in all_paths:
        path_data = []
        for command in path:
            path_data.append(command.to_d(precision))
        
        path_element = ElementTree.Element('path')
        path_element.set('d', ' '.join(path_data))
        svg.append(path_element)

    # Determine SVG dimensions
    svg_width = round(input_width, precision)
    svg_height = round(input_height, precision)
    
    svg.set('viewBox', f'0 0 {svg_width} {svg_height}')
    svg.set('width', f'{svg_width}mm')
    svg.set('height', f'{svg_height}mm')
    
    with open(output_path, 'w') as f:
        f.write(pretty_xml(svg))

def curve_extrema(p0, p1, p2, p3):
    """Returns the points where a cubic Bezier segment turns around on the x or y axis"""
    points = []
    
    for axis in (0, 1):
        # Solve a*t^2 + b*t + c = 0, the derivative of the curve on this axis
        a = -p0[axis] + 3.0 * p1[axis] - 3.0 * p2[axis] + p3[axis]
        b = 2.0 * (p0[axis] - 2.0 * p1[axis] + p2[axis])
        c = p1[axis] - p0[axis]
        discriminant = b * b - 4.0 * a * c
        
        if discriminant < 0.0:
            continue
        
        # This form stays accurate when a is at or near zero
        q = -0.5 * (b + copysign(sqrt(discriminant), b))
        roots = []
        if a != 0.0:
            roots.append(q / a)
        if q != 0.0:
            roots.append(c / q)
        
        for t in roots:
            if 0.0 < t < 1.0:
                u = 1.0 - t
                points.append(p0 * u**3 + p1 * (3.0 * u * u * t) + p2 * (3.0 * u * t * t) + p3 * t**3)
    
    return points

def to_world_2d(co, matrix):
    """Applies the object's transform to a point and drops the z-axis"""
    return (matrix @ co.to_3d()).to_2d()

def convert_poly(spline, matrix):
    path = []
    
    for i, point in enumerate(spline.points):
        pos = to_world_2d(point.co, matrix)
        
        if i == 0:
            path.append(MoveTo(pos))
        else:
            path.append(LineTo(pos))
    
    if spline.use_cyclic_u:
        path.append(ClosePath())
    
    return path

def convert_bezier(spline, matrix):
    path = []
    prev_handle_2 = None
    
    for point in spline.bezier_points:
        control_point = to_world_2d(point.co, matrix)
        handle_1 = to_world_2d(point.handle_left, matrix)
        handle_2 = to_world_2d(point.handle_right, matrix)
        
        if not path:
            path.append(MoveTo(control_point))
        else:
            path.append(CurveTo(control_point, prev_handle_2, handle_1))

        prev_handle_2 = handle_2
        
    if spline.use_cyclic_u:
        # Curve to the beginning point when closing
        first_point = spline.bezier_points[0]
        first_control_point = to_world_2d(first_point.co, matrix)
        first_handle_1 = to_world_2d(first_point.handle_left, matrix)
        
        path.append(CurveTo(first_control_point, prev_handle_2, first_handle_1))
        path.append(ClosePath())
    
    return path


def pretty_xml(elem):
    """Returns a pretty-printed XML string for the Element"""

    rough_string = ElementTree.tostring(elem, 'unicode')
    reparsed = minidom.parseString(rough_string)
    
    return reparsed.toprettyxml(indent='  ')

class EXPORT_OT_curve_to_svg(bpy.types.Operator, ExportHelper):
    """Export the selected curves to an SVG file"""
    bl_idname = 'export_scene.curve_to_svg'
    bl_label = 'Export Curves to SVG'
    
    filename_ext = '.svg'
    filter_glob: StringProperty(default='*.svg', options={'HIDDEN'})
    
    unit_scale: FloatProperty(
        name='Unit Scale',
        description='The amount to scale all points. Points are in meters by default, so 1000 converts them to millimeters',
        default=1000.0,
        min=0.0001,
    )
    precision: IntProperty(
        name='Precision',
        description='The amount of numbers following the decimal when writing values to the SVG',
        default=4,
        min=0,
        max=10,
    )
    
    def execute(self, context):
        try:
            export_svg(context.selected_objects, self.filepath, self.unit_scale, self.precision)
        except (ValueError, OSError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        
        self.report({'INFO'}, f'Exported {self.filepath}')
        return {'FINISHED'}

def menu_func_export(self, context):
    self.layout.operator(EXPORT_OT_curve_to_svg.bl_idname, text='Curves to SVG (.svg)')

def register():
    bpy.utils.register_class(EXPORT_OT_curve_to_svg)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)

def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.utils.unregister_class(EXPORT_OT_curve_to_svg)

if __name__ == '__main__':
    register()