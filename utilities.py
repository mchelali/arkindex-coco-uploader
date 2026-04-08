def format_coco_polygon(coco_seg):
    """
    Transforme une liste plate COCO [x1, y1, x2, y2...]
    en liste de points Arkindex [[x1, y1], [x2, y2]...]
    """
    # Si la segmentation est une liste de listes (standard COCO)
    if isinstance(coco_seg, list) and len(coco_seg) > 0:
        points = coco_seg[0] if isinstance(coco_seg[0], list) else coco_seg
        return [[points[i], points[i + 1]] for i in range(0, len(points), 2)]
    return []
