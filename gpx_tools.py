
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from datetime import datetime, timezone

def route_to_gpx(route, name='RunRoute'):
    root=Element('gpx', {'version':'1.1','creator':'RunRoute','xmlns':'http://www.topografix.com/GPX/1/1'})
    metadata=SubElement(root,'metadata'); SubElement(metadata,'name').text=name
    trk=SubElement(root,'trk'); SubElement(trk,'name').text=name
    seg=SubElement(trk,'trkseg')
    for latlon, alt in zip(route['coordinates'], route['altitudes']):
        lat,lon=latlon
        point=SubElement(seg,'trkpt', {'lat':f'{lat:.7f}','lon':f'{lon:.7f}'})
        if alt is not None: SubElement(point,'ele').text=f'{alt:.1f}'
    return minidom.parseString(tostring(root,encoding='utf-8')).toprettyxml(indent='  ',encoding='utf-8')
