import os, base64

image_path = r'image_path'
out_dir = r'destination_path'
os.makedirs(out_dir, exist_ok=True)
svg_path = os.path.join(out_dir, 'logo.svg')

if os.path.exists(image_path):
    with open(image_path, 'rb') as f:
        img_data = base64.b64encode(f.read()).decode('utf-8')
    
    svg_content = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="100%" height="100%">
    <image href="data:image/png;base64,{img_data}" width="512" height="512" x="0" y="0" />
</svg>'''
    
    with open(svg_path, 'w', encoding='utf-8') as f:
        f.write(svg_content)
    print('Logo converted to SVG.')
else:
    print('image.png not found!')
