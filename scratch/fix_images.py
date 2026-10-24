"""Fix failed image downloads with alternate Unsplash URLs."""
import os
import urllib.request
import ssl
import time

BASE_DIR = r'c:\Users\vigne\Desktop\Suvai-Organics'
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

# Failed images with alternate URLs
fixes = [
    {
        'filename': 'suvai_groundnut_oil.jpg',
        'urls': [
            'https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1609525313344-a56dfe55c8dd?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1620706857370-e1b9770e8bb1?auto=format&fit=crop&w=800&q=80',
        ]
    },
    {
        'filename': 'suvai_black_rice.jpg',
        'urls': [
            'https://images.unsplash.com/photo-1536304993881-460587354d38?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1563252722-6434563a860d?auto=format&fit=crop&w=800&q=80',
        ]
    },
    {
        'filename': 'suvai_horse_gram.jpg',
        'urls': [
            'https://images.unsplash.com/photo-1585996839935-eb1ce9e5de6a?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1547050605-2f268cd5daf0?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80',
        ]
    },
    {
        'filename': 'suvai_urad_dal.jpg',
        'urls': [
            'https://images.unsplash.com/photo-1585996839935-eb1ce9e5de6a?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1506459225024-1428097a7e18?auto=format&fit=crop&w=800&q=80',
            'https://images.unsplash.com/photo-1563252722-6434563a860d?auto=format&fit=crop&w=800&q=80',
        ]
    },
]

for fix in fixes:
    dest = os.path.join(UPLOAD_DIR, fix['filename'])
    if os.path.exists(dest) and os.path.getsize(dest) > 5000:
        print(f"[SKIP] {fix['filename']} already exists ({os.path.getsize(dest)} bytes)")
        continue
    
    success = False
    for url in fix['urls']:
        try:
            print(f"[DL] {fix['filename']} from {url[:60]}...")
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
                data = resp.read()
                if len(data) > 1000:
                    with open(dest, 'wb') as f:
                        f.write(data)
                    print(f"[OK] {fix['filename']} ({len(data):,} bytes)")
                    success = True
                    break
        except Exception as e:
            print(f"[ERR] {e}")
            time.sleep(1)
    
    if not success:
        print(f"[FAIL] Could not download {fix['filename']}")

print("\nDone fixing images!")
