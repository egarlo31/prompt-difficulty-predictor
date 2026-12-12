"""Render evaluation per-class metrics as a standalone SVG without plotting dependencies."""
import html
import json
from pathlib import Path
p = Path(__file__).resolve().parent
r = json.loads((p / 'comparison.json').read_text())
classes = r['class_order']
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="500" viewBox="0 0 1050 500">',
       '<rect width="1050" height="500" fill="white"/>',
       '<text x="40" y="35" font-family="sans-serif" font-size="22">TACO evaluation: per-class performance (n=30 per class)</text>',
       '<text x="40" y="60" font-family="sans-serif" font-size="13">Balanced diagnostic sample; training overlap unknown</text>',
       '<rect x="710" y="22" width="14" height="14" fill="#64748b"/><text x="730" y="34" font-family="sans-serif" font-size="13">Argmax</text>',
       '<rect x="815" y="22" width="14" height="14" fill="#2563eb"/><text x="835" y="34" font-family="sans-serif" font-size="13">Threshold</text>']
for ci,c in enumerate(classes):
    x0=40+ci*250
    svg.append(f'<text x="{x0}" y="95" font-family="sans-serif" font-size="16">{html.escape(c)}</text>')
    for mi,metric in enumerate(('precision','recall','f1')):
        y=120+mi*105
        svg.append(f'<text x="{x0}" y="{y}" font-family="sans-serif" font-size="13">{metric.title()}</text>')
        for j,policy in enumerate(('argmax','threshold')):
            value=r['partitions']['evaluation'][policy]['per_class'][c][metric]
            yy=y+8+j*30
            svg.append(f'<rect x="{x0}" y="{yy}" width="{value*190:.2f}" height="20" fill="{["#64748b", "#2563eb"][j]}"/>')
            svg.append(f'<text x="{x0+194}" y="{yy+15}" font-family="sans-serif" font-size="12">{value:.2f}</text>')
svg.append('</svg>')
(p/'per_class.svg').write_text('\n'.join(svg), encoding='utf-8')
