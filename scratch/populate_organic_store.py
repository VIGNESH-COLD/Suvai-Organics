"""
Suvai Organics — Real-World Organic Store Product & Gallery Populator
=====================================================================
Populates the database with authentic South Indian organic products and
gallery images that reflect a genuine Tamil Nadu organic store.

Products use realistic Tamil names, proper INR pricing, and correct
category groupings. Gallery images showcase real organic farming scenes.

Usage:
    cd Suvai-Organics
    python scratch/populate_organic_store.py
"""

import os
import sys
import sqlite3
import urllib.request
import ssl
import time

BASE_DIR = r'c:\Users\vigne\Desktop\Suvai-Organics'
DB_PATH = os.path.join(BASE_DIR, 'data', 'suvai.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')
GALLERY_DIR = os.path.join(BASE_DIR, 'static', 'uploads', 'gallery')

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(GALLERY_DIR, exist_ok=True)

# SSL context for downloads
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def download_file(url, target_path, retries=3):
    """Download a file with retry logic."""
    if os.path.exists(target_path) and os.path.getsize(target_path) > 5000:
        print(f"  [SKIP] Already exists: {os.path.basename(target_path)}")
        return True
    for attempt in range(retries):
        try:
            print(f"  [DL] {os.path.basename(target_path)}...")
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
                data = resp.read()
                if len(data) < 1000:
                    print(f"  [WARN] File too small ({len(data)} bytes), retrying...")
                    continue
                with open(target_path, 'wb') as out_f:
                    out_f.write(data)
                print(f"  [OK] {os.path.basename(target_path)} ({len(data):,} bytes)")
                return True
        except Exception as e:
            print(f"  [ERR] Attempt {attempt + 1}/{retries}: {e}")
            time.sleep(2)
    print(f"  [FAIL] Could not download: {os.path.basename(target_path)}")
    return False


# ═══════════════════════════════════════════════════════════════════
# PRODUCT CATALOG — Authentic Tamil Nadu Organic Store Products
# ═══════════════════════════════════════════════════════════════════
#
# Categories:
#   Cold-Pressed Oils  — Traditional marachekku / chekku oils
#   Millets & Grains   — Native unpolished millets and heritage rice
#   Honey & Sweeteners — Wild honey, palm jaggery, nattu sakkarai
#   Spices & Masalas   — Stone-ground traditional spices
#   Dairy & Ghee       — A2 cow ghee, buffalo ghee
#   Pulses & Lentils   — Native dals and legumes
#   Health Foods       — Herbal mixes, traditional health powders

products_data = [
    # ── Cold-Pressed Oils ──────────────────────────────────────────
    {
        'sku': 'SUV-OIL-001',
        'name': 'Marachekku Coconut Oil (Cold-Pressed)',
        'category': 'Cold-Pressed Oils',
        'price': 320.00,
        'stock': 50,
        'description': 'Traditional wood-pressed (marachekku) virgin coconut oil extracted from sun-dried copra. No heat, no chemicals. Ideal for South Indian cooking, oil baths, and hair care. Rich in lauric acid and MCTs.',
        'url': 'https://images.unsplash.com/photo-1526947425960-945c6e72858f?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_coconut_oil.jpg'
    },
    {
        'sku': 'SUV-OIL-002',
        'name': 'Nallennai — Wood-Pressed Sesame Oil',
        'category': 'Cold-Pressed Oils',
        'price': 380.00,
        'stock': 40,
        'description': 'Authentic nallennai (gingelly oil) extracted using traditional wooden cold-press. The foundation of Tamil cooking — perfect for tempering, pickles, and body massage. Naturally rich in vitamin E and antioxidants.',
        'url': 'https://images.unsplash.com/photo-1474979266404-7eaacbcd87c5?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_sesame_oil.jpg'
    },
    {
        'sku': 'SUV-OIL-003',
        'name': 'Chekku Groundnut Oil (Cold-Pressed)',
        'category': 'Cold-Pressed Oils',
        'price': 280.00,
        'stock': 55,
        'description': 'Pure cold-pressed groundnut oil from native peanut varieties. Aromatic, nutty, and ideal for deep frying, snacks, and everyday cooking. Zero preservatives, unrefined and unbleached.',
        'url': 'https://images.unsplash.com/photo-1599451897608-92040c8d09c0?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_groundnut_oil.jpg'
    },

    # ── Millets & Grains ───────────────────────────────────────────
    {
        'sku': 'SUV-MIL-001',
        'name': 'Thinai — Foxtail Millet (Unpolished)',
        'category': 'Millets & Grains',
        'price': 110.00,
        'stock': 80,
        'description': 'Organically grown unpolished foxtail millet (thinai). Excellent source of iron, fiber, and complex carbohydrates. Ideal for dosa, idli batter, upma, and sweet pongal. Diabetic-friendly.',
        'url': 'https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_foxtail_millet.jpg'
    },
    {
        'sku': 'SUV-MIL-002',
        'name': 'Kambu — Pearl Millet (Bajra)',
        'category': 'Millets & Grains',
        'price': 95.00,
        'stock': 70,
        'description': 'Native pearl millet (kambu/bajra) rich in protein, iron, and magnesium. Traditional staple for kambu dosai, koozh (porridge), and rotis. High in dietary fiber and gluten-free.',
        'url': 'https://images.unsplash.com/photo-1574943320219-553eb213f72d?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_pearl_millet.jpg'
    },
    {
        'sku': 'SUV-GRN-001',
        'name': 'Mappillai Samba Rice — Heritage Red Rice',
        'category': 'Millets & Grains',
        'price': 145.00,
        'stock': 60,
        'description': 'Ancient Tamil Nadu heirloom red rice ("Bridegroom\'s Rice") known for its stamina-building properties. Unpolished, high in zinc, iron, and fiber. Makes excellent biryani and pongal.',
        'url': 'https://images.unsplash.com/photo-1536304993881-460587354d38?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_mappillai_samba.jpg'
    },
    {
        'sku': 'SUV-GRN-002',
        'name': 'Karuppu Kavuni Rice — Black Rice',
        'category': 'Millets & Grains',
        'price': 180.00,
        'stock': 35,
        'description': 'Premium black forbidden rice (karuppu kavuni arisi) prized for its rich anthocyanin content and nutty flavor. Traditionally used in temple offerings and festive sweet dishes. Unpolished and organic.',
        'url': 'https://images.unsplash.com/photo-1551887373-6edba6dacbb1?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_black_rice.jpg'
    },

    # ── Honey & Sweeteners ─────────────────────────────────────────
    {
        'sku': 'SUV-HON-001',
        'name': 'Wild Forest Honey — Raw & Unprocessed',
        'category': 'Honey & Sweeteners',
        'price': 480.00,
        'stock': 30,
        'description': 'Raw wild honey harvested sustainably from forest bee colonies in the Western Ghats. Unpasteurized, unfiltered, with live enzymes and pollen. Rich in antioxidants with natural antibacterial properties.',
        'url': 'https://images.unsplash.com/photo-1587049352846-4a222e784d38?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_wild_honey.jpg'
    },
    {
        'sku': 'SUV-SWT-001',
        'name': 'Karupatti — Palm Jaggery (Organic)',
        'category': 'Honey & Sweeteners',
        'price': 220.00,
        'stock': 45,
        'description': 'Pure organic palm jaggery (karupatti) made from palmyra palm sap. Unrefined, chemical-free sweetener rich in iron, calcium, and B-vitamins. Perfect for karupatti coffee, payasam, and traditional sweets.',
        'url': 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_palm_jaggery.jpg'
    },
    {
        'sku': 'SUV-SWT-002',
        'name': 'Nattu Sakkarai — Country Sugar',
        'category': 'Honey & Sweeteners',
        'price': 90.00,
        'stock': 65,
        'description': 'Traditional unrefined cane sugar (nattu sakkarai / vellam) from native sugarcane varieties. No bleaching, no sulphur processing. Retains natural minerals like iron, potassium, and calcium.',
        'url': 'https://images.unsplash.com/photo-1558642452-9d2a7deb7f62?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_country_sugar.jpg'
    },

    # ── Spices & Masalas ───────────────────────────────────────────
    {
        'sku': 'SUV-SPC-001',
        'name': 'Salem Manjal — Turmeric Powder (Stone-Ground)',
        'category': 'Spices & Masalas',
        'price': 165.00,
        'stock': 85,
        'description': 'Premium Salem variety turmeric root, sun-dried and stone-ground at low speed to preserve curcumin (5%+ content). Deep golden color, earthy aroma. No artificial coloring or adulteration.',
        'url': 'https://images.unsplash.com/photo-1615485290382-441e4d049cb5?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_turmeric.jpg'
    },
    {
        'sku': 'SUV-SPC-002',
        'name': 'Kuzhambhu Milagai — Sambar Chilli Powder',
        'category': 'Spices & Masalas',
        'price': 140.00,
        'stock': 60,
        'description': 'Stone-ground chilli powder from native Ramnad Mundu and Guntur varieties. Deep red color with balanced heat — perfect for sambar, kuzhambhu, and rasam. No added color or starch.',
        'url': 'https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_chilli_powder.jpg'
    },
    {
        'sku': 'SUV-SPC-003',
        'name': 'Karuveppilai Podi — Curry Leaf Powder',
        'category': 'Spices & Masalas',
        'price': 120.00,
        'stock': 50,
        'description': 'Sun-dried and stone-ground organic curry leaf (karuveppilai) powder. Traditional Tamil health supplement rich in iron and folic acid. Mix with hot rice and ghee or sprinkle on idli and dosa.',
        'url': 'https://images.unsplash.com/photo-1506905925346-21bda4d32df4?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_curry_leaf_powder.jpg'
    },

    # ── Dairy & Ghee ───────────────────────────────────────────────
    {
        'sku': 'SUV-GHE-001',
        'name': 'A2 Desi Cow Ghee — Bilona Method',
        'category': 'Dairy & Ghee',
        'price': 890.00,
        'stock': 20,
        'description': 'Premium A2 ghee prepared using the traditional bilona (hand-churned) method from grass-fed native Gir and Kangayam cow milk curd. Golden granular texture, rich nutty aroma. Ideal for rice, rotis, and Ayurvedic use.',
        'url': 'https://images.unsplash.com/photo-1628088062854-d1870b4553da?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_a2_ghee.jpg'
    },

    # ── Pulses & Lentils ───────────────────────────────────────────
    {
        'sku': 'SUV-DAL-001',
        'name': 'Kollu — Horse Gram (Whole)',
        'category': 'Pulses & Lentils',
        'price': 130.00,
        'stock': 55,
        'description': 'Native horse gram (kollu) — a protein-rich ancient pulse used in Tamil rasam, kollu podi, and curries. Known for its fat-burning properties and high iron content. Organically cultivated.',
        'url': 'https://images.unsplash.com/photo-1515543904813-6407780e91e1?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_horse_gram.jpg'
    },
    {
        'sku': 'SUV-DAL-002',
        'name': 'Ulundhu — Black Urad Dal (Whole)',
        'category': 'Pulses & Lentils',
        'price': 160.00,
        'stock': 50,
        'description': 'Whole black urad dal (ulundhu) essential for making authentic idli, dosa, and vada batter. Organically grown native variety with high protein and calcium. Unpolished for maximum nutrition.',
        'url': 'https://images.unsplash.com/photo-1612257416648-ee7a6c5b1c7b?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_urad_dal.jpg'
    },

    # ── Health Foods ───────────────────────────────────────────────
    {
        'sku': 'SUV-HLT-001',
        'name': 'Sukku Malli Coffee — Dry Ginger Herbal Mix',
        'category': 'Health Foods',
        'price': 195.00,
        'stock': 40,
        'description': 'Traditional Tamil herbal coffee blend of dry ginger (sukku), coriander seeds (malli), pepper, and palm jaggery. A natural immunity booster and cold remedy. Caffeine-free, hand-roasted and stone-ground.',
        'url': 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=800&q=80',
        'filename': 'suvai_herbal_coffee.jpg'
    },
]


# ═══════════════════════════════════════════════════════════════════
# GALLERY — Authentic Organic Farm & Process Photos
# ═══════════════════════════════════════════════════════════════════

gallery_data = [
    {
        'caption': 'Golden Paddy Fields in Tamil Nadu Delta Region',
        'category': 'Farming',
        'url': 'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_paddy_fields.jpg'
    },
    {
        'caption': 'Traditional Marachekku (Wooden Oil Press) at Work',
        'category': 'Process',
        'url': 'https://images.unsplash.com/photo-1473093295043-cdd812d0e601?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_wood_press.jpg'
    },
    {
        'caption': 'Wild Bee Keeping in the Western Ghats Forests',
        'category': 'Nature',
        'url': 'https://images.unsplash.com/photo-1558642452-9d2a7deb7f62?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_bee_keeping.jpg'
    },
    {
        'caption': 'Organic Vegetable Harvest from Our Partner Farms',
        'category': 'Harvest',
        'url': 'https://images.unsplash.com/photo-1464226184884-fa280b87c399?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_organic_harvest.jpg'
    },
    {
        'caption': 'Native Kangayam Cows Grazing on Organic Pastures',
        'category': 'Livestock',
        'url': 'https://images.unsplash.com/photo-1500595046743-cd271d694d30?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_native_cows.jpg'
    },
    {
        'caption': 'Sustainable Organic Soil Preparation and Composting',
        'category': 'Process',
        'url': 'https://images.unsplash.com/photo-1595974482597-4b8da8879bc5?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_soil_prep.jpg'
    },
    {
        'caption': 'Sun-Drying of Organic Millets in Village Courtyard',
        'category': 'Process',
        'url': 'https://images.unsplash.com/photo-1574943320219-553eb213f72d?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_millet_drying.jpg'
    },
    {
        'caption': 'Freshly Harvested Organic Spices — Turmeric & Chillies',
        'category': 'Harvest',
        'url': 'https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=1200&q=80',
        'filename': 'gallery_spices_harvest.jpg'
    },
]


def main():
    print("=" * 65)
    print("  Suvai Organics - Product & Gallery Populator")
    print("  Authentic Tamil Nadu Organic Store Catalog")
    print("=" * 65)

    # ── Step 1: Download Product Images ──
    print("\n[*] Downloading Product Images...")
    for p in products_data:
        dest = os.path.join(UPLOAD_DIR, p['filename'])
        download_file(p['url'], dest)

    # ── Step 2: Download Gallery Images ──
    print("\n[*] Downloading Gallery Images...")
    for g in gallery_data:
        dest = os.path.join(GALLERY_DIR, g['filename'])
        download_file(g['url'], dest)

    # ── Step 3: Update Database ──
    print("\n[*] Updating Database...")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Deactivate all existing products first
    c.execute("UPDATE product SET is_active = 0")
    print("  [INFO] Deactivated all existing products")

    # Remove old gallery items
    c.execute("DELETE FROM gallery_item")
    print("  [INFO] Cleared old gallery items")

    # Insert/Update Products
    print("\n  [+] Inserting Products:")
    for p in products_data:
        c.execute("SELECT id FROM product WHERE sku = ?", (p['sku'],))
        existing = c.fetchone()
        if existing:
            c.execute("""
                UPDATE product 
                SET name = ?, description = ?, price = ?, category = ?, 
                    stock = ?, image_filename = ?, is_active = 1
                WHERE id = ?
            """, (p['name'], p['description'], p['price'], p['category'],
                  p['stock'], p['filename'], existing[0]))
            print(f"     [OK] Updated: {p['name']}")
        else:
            c.execute("""
                INSERT INTO product (sku, name, description, price, category, stock, image_filename, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (p['sku'], p['name'], p['description'], p['price'],
                  p['category'], p['stock'], p['filename']))
            print(f"     [OK] Inserted: {p['name']}")

    # Insert Gallery Items
    print("\n  [+] Inserting Gallery Items:")
    for g in gallery_data:
        c.execute("""
            INSERT INTO gallery_item (filename, caption, category)
            VALUES (?, ?, ?)
        """, (g['filename'], g['caption'], g['category']))
        print(f"     [OK] {g['caption']}")

    conn.commit()

    # ── Step 4: Verify ──
    print("\n" + "-" * 65)
    print("  VERIFICATION")
    print("-" * 65)

    c.execute("SELECT COUNT(*) FROM product WHERE is_active = 1")
    product_count = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM gallery_item")
    gallery_count = c.fetchone()[0]
    c.execute("SELECT DISTINCT category FROM product WHERE is_active = 1 ORDER BY category")
    categories = [row[0] for row in c.fetchall()]

    print(f"\n  Active Products: {product_count}")
    print(f"  Gallery Items:   {gallery_count}")
    print(f"  Categories:      {', '.join(categories)}")

    print("\n  Product Catalog:")
    c.execute("""
        SELECT sku, name, category, price, stock 
        FROM product WHERE is_active = 1 
        ORDER BY category, name
    """)
    for row in c.fetchall():
        print(f"     {row[0]} | Rs.{row[3]:>7.2f} | {row[4]:>3} qty | {row[2]:<20} | {row[1]}")

    conn.close()
    print("\n" + "=" * 65)
    print("  All done! Suvai Organics store is ready.")
    print("=" * 65)


if __name__ == '__main__':
    main()
