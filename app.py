import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import re
from supabase import create_client, Client

st.set_page_config(page_title="Kamus SKU SYB", page_icon="📦", layout="centered")

ADMIN_PASSWORD = "admin123"

SUPABASE_URL = "https://cswevaxdtjnkakppsowx.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNzd2V2YXhkdGpua2FrcHBzb3d4Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTI5NjM2NjQsImV4cCI6MjEwODUzOTY2NH0.iuAcjRRuF20fOhA7X2Z9QPEiEm9I2z4Typb6yLs9Zss"

@st.cache_resource
def init_supabase():
    return create_client(SUPABASE_URL, SUPABASE_KEY)

supabase = init_supabase()

st.title("📦 Kamus & Management SKU SYB")

tab1, tab2, tab3, tab4 = st.tabs(["🔍 Cari SKU", "📖 Daftar Semua SKU", "➕ Tambah SKU Baru", "✏️ Edit & Hapus SKU"])

@st.cache_data(ttl=300)
def generate_next_sku(prefix):
    res = supabase.table("skus").select("sku_code").like("sku_code", f"{prefix}%").limit(5000).execute()
    
    used_numbers = set()
    pad_length = 3 if prefix == "SYB" else 2
    
    if res.data:
        for item in res.data:
            code = item['sku_code'].strip().upper()
            match = re.fullmatch(rf"{re.escape(prefix)}(\d+)", code)
            if match:
                num_str = match.group(1)
                used_numbers.add(int(num_str))
                if len(num_str) > pad_length:
                    pad_length = len(num_str)
    
    candidate = 1
    while candidate in used_numbers:
        candidate += 1
        
    return f"{prefix}{candidate:0{pad_length}d}"

def format_isi_produk(items):
    parts = []
    for item in items:
        if item.get('sku') or item.get('name'):
            qty = int(item.get('qty', 1))
            unit = "pc" if qty == 1 else "pcs"
            name = item.get('name') or item.get('sku')
            parts.append(f"{qty} {unit} , {name}")
    return " + ".join(parts)

def split_variasi_dan_isi(display_name):
    text = str(display_name or "").strip()
    if "|" in text:
        parts = text.split("|", 1)
        variasi = parts[0].strip() if parts[0].strip() else "-"
        isi = parts[1].strip() if parts[1].strip() else "-"
        return variasi, isi
    return "-", text if text else "-"

@st.cache_data(ttl=300)
def get_all_skus_cached():
    res = supabase.table("skus").select("sku_code, display_name, barcode").order("sku_code").limit(5000).execute()
    return res.data if res.data else []

@st.cache_data(ttl=300)
def get_all_components_cached():
    res = supabase.table("sku_components").select("parent_sku, qty, product_name, child_sku, barcode").limit(10000).execute()
    return res.data if res.data else []

@st.cache_data(ttl=300)
def get_satuan_options():
    res = supabase.table("skus").select("sku_code, display_name, barcode").not_.like("sku_code", "BPO%").order("display_name").limit(5000).execute()
    options = ["-- Pilih Produk Satuan --"]
    mapping = {}
    barcode_by_sku = {}
    label_by_sku = {}
    label_by_name = {}
    
    if res.data:
        for item in res.data:
            s_code = item['sku_code'].strip()
            disp_name = item['display_name'].strip()
            bc = str(item.get('barcode') or "").strip()
            
            option_label = f"{s_code} - {disp_name}"
            options.append(option_label)
            
            mapping[option_label] = {
                "sku": s_code, 
                "name": disp_name, 
                "barcode": bc
            }
            barcode_by_sku[s_code.upper()] = bc
            label_by_sku[s_code.upper()] = option_label
            label_by_name[disp_name.upper()] = option_label
            
    return options, mapping, barcode_by_sku, label_by_sku, label_by_name

satuan_options, satuan_mapping, barcode_lookup, label_by_sku, label_by_name = get_satuan_options()

def filter_skus_in_memory(term, all_skus, all_comps):
    term_clean = term.strip().lower()
    if not term_clean:
        return None
        
    matched = set()
    for item in all_skus:
        sku_c = str(item.get('sku_code') or '').lower()
        disp_n = str(item.get('display_name') or '').lower()
        bc = str(item.get('barcode') or '').lower()
        if term_clean in sku_c or term_clean in disp_n or term_clean in bc:
            matched.add(item['sku_code'])
            
    for comp in all_comps:
        p_name = str(comp.get('product_name') or '').lower()
        c_sku = str(comp.get('child_sku') or '').lower()
        bc = str(comp.get('barcode') or '').lower()
        if term_clean in p_name or term_clean in c_sku or term_clean in bc:
            matched.add(comp['parent_sku'])
            
    return matched

def reset_search_fields():
    st.session_state["search_q1"] = ""
    st.session_state["search_q2"] = ""
    st.session_state["search_q3"] = ""

# --- TAB 1: CARI SKU ---
with tab1:
    # Blok 1 set yang terkunci diam di atas (Teks petunjuk + Produk 1-3 + Reset + Banner hasil)
    with st.container():
        st.markdown("<span id='fixed-tab1-header'></span>", unsafe_allow_html=True)
        st.write("Cari berdasarkan **Kode SKU**, **Barcode**, **Variasi**, atau kombinasi **Isi / Nama Produk**.")
        
        col_q1, col_reset = st.columns([5, 1])
        with col_q1:
            query_1 = st.text_input(
                "Kata Kunci / Produk 1:", 
                placeholder="Contoh: SYB001, BPO67, atau TONER BADAN COKLAT...", 
                key="search_q1"
            ).strip()
        with col_reset:
            st.write(" ")
            st.write(" ")
            st.button("🔄 Reset", key="btn_reset_search", on_click=reset_search_fields, use_container_width=True)

        col_q2, col_q3 = st.columns(2)
        with col_q2:
            query_2 = st.text_input(
                "Produk 2 (Opsional):", 
                placeholder="Filter tambahan produk ke-2...", 
                key="search_q2"
            ).strip()
        with col_q3:
            query_3 = st.text_input(
                "Produk 3 (Opsional):", 
                placeholder="Filter tambahan produk ke-3...", 
                key="search_q3"
            ).strip()

        active_queries = [q for q in [query_1, query_2, query_3] if q]
        all_matches = []
        label_query = ""

        if active_queries:
            all_skus_cached = get_all_skus_cached()
            all_comps_cached = get_all_components_cached()
            sku_dict = {item['sku_code']: item for item in all_skus_cached}
            
            comps_by_parent = {}
            for c in all_comps_cached:
                p_sku = c['parent_sku']
                comps_by_parent.setdefault(p_sku, []).append(c)

            exact_single = None
            if len(active_queries) == 1:
                q_up = active_queries[0].upper()
                if q_up in sku_dict:
                    exact_single = {q_up}

            if exact_single:
                matched_skus = exact_single
            else:
                result_sets = [filter_skus_in_memory(q, all_skus_cached, all_comps_cached) for q in active_queries]
                matched_skus = set.intersection(*result_sets) if result_sets else set()

            label_query = " + ".join([f"'{q}'" for q in active_queries])

            if matched_skus:
                all_matches = sorted([sku_dict[s] for s in matched_skus if s in sku_dict], key=lambda x: x['sku_code'])
                st.success(f"Ditemukan **{len(all_matches)}** hasil pencarian untuk: **{label_query}**")
            else:
                st.error(f"Tidak ditemukan data SKU atau paket bundling yang memuat kombinasi: **{label_query}**")

    # Kontainer daftar kartu hasil di bawah blok tetap
    with st.container():
        st.markdown("<span id='scrollable-tab1-results'></span>", unsafe_allow_html=True)
        if active_queries and all_matches:
            for item in all_matches:
                sku_code = item['sku_code']
                display_name = item['display_name']
                barcode_master = str(item.get('barcode') or "").strip()
                variasi_text, isi_produk_text = split_variasi_dan_isi(display_name)
                
                with st.expander(f"📦 **{sku_code}** - {display_name}", expanded=True if len(all_matches) <= 3 else False):
                    st.markdown(
                        f"**Kode SKU:** <span style='background-color: #FFE600; color: #000000; font-weight: bold; padding: 2px 8px; border-radius: 4px; font-size: 1.05em;'>{sku_code}</span>",
                        unsafe_allow_html=True
                    )
                    
                    comps = comps_by_parent.get(sku_code, [])
                    
                    comp_rows = []
                    comp_barcodes = []
                    for c in comps:
                        c_sku = str(c.get('child_sku') or "").strip()
                        c_bc = str(c.get('barcode') or "").strip()
                        if not c_bc and c_sku.upper() in barcode_lookup:
                            c_bc = barcode_lookup[c_sku.upper()]
                        if c_bc and c_bc not in comp_barcodes:
                            comp_barcodes.append(c_bc)
                        comp_rows.append({
                            "QTY": c.get('qty', 1),
                            "SKU Satuan": c_sku if c_sku else "-",
                            "Nama Produk": c.get('product_name', '-'),
                            "Barcode": c_bc if c_bc else "-"
                        })
                    
                    if barcode_master:
                        st.write(f"**Barcode:** `{barcode_master}`")
                    elif comp_barcodes:
                        st.write(f"**Barcode Produk:** `{' | '.join(comp_barcodes)}`")
                    else:
                        st.write("**Barcode:** `-`")
                        
                    st.write(f"**Variasi:** {variasi_text}")
                    st.write(f"**Isi Produk:** {isi_produk_text}")
                    
                    if comp_rows:
                        st.write("**Rincian / Komposisi Produk:**")
                        df_comp = pd.DataFrame(comp_rows)
                        st.table(df_comp[["QTY", "SKU Satuan", "Nama Produk", "Barcode"]])
                    else:
                        st.info("SKU ini tidak memiliki rincian komponen bundling tambahan.")

# --- TAB 2: DAFTAR SEMUA SKU ---
with tab2:
    st.markdown("<span id='tab2-top-anchor'></span>", unsafe_allow_html=True)
    col_t2_1, col_t2_2 = st.columns([4, 1])
    with col_t2_1:
        st.subheader("📖 Dictionary Semua SKU")
    with col_t2_2:
        if st.button("🔄 Refresh Data", key="btn_refresh_all"):
            st.cache_data.clear()
            st.rerun()
            
    all_skus_data = get_all_skus_cached()

    if all_skus_data:
        raw_data = []
        for item in all_skus_data:
            v_txt, i_txt = split_variasi_dan_isi(item["display_name"])
            raw_data.append({
                "Kode SKU": item["sku_code"],
                "Variasi": v_txt,
                "Isi Produk": i_txt,
                "Barcode": item.get("barcode") or "-"
            })
        df_skus = pd.DataFrame(raw_data)
        
        filter_text = st.text_input("🔎 Filter daftar (cari kode / variasi / isi produk / barcode):", "").strip()
        if filter_text:
            df_filt = df_skus[
                df_skus['Kode SKU'].str.contains(filter_text, case=False, na=False, regex=False) |
                df_skus['Variasi'].str.contains(filter_text, case=False, na=False, regex=False) |
                df_skus['Isi Produk'].str.contains(filter_text, case=False, na=False, regex=False) |
                df_skus['Barcode'].str.contains(filter_text, case=False, na=False, regex=False)
            ]
            st.dataframe(df_filt, use_container_width=True, hide_index=True, height=480)
        else:
            st.dataframe(df_skus, use_container_width=True, hide_index=True, height=480)

# --- TAB 3: TAMBAH SKU BARU ---
with tab3:
    st.markdown("<span id='tab3-top-anchor'></span>", unsafe_allow_html=True)
    st.subheader("➕ Input SKU Master / Bundling Baru")
    
    if "tab3_form_ver" not in st.session_state:
        st.session_state["tab3_form_ver"] = 0
        
    f_ver = st.session_state["tab3_form_ver"]
    
    flash_t3 = st.session_state.pop("flash_msg_tab3", None)
    if flash_t3:
        st.success(f"✅ {flash_t3}")
        st.toast(flash_t3, icon="✅")
    
    if "auth_tab3" not in st.session_state:
        st.session_state.auth_tab3 = False

    if not st.session_state.auth_tab3:
        st.warning("🔒 Khusus Admin: Masukkan password untuk membuka form tambah SKU.")
        pwd_t3 = st.text_input("Password Admin (Tambah SKU):", type="password", key="pwd_tab3")
        if st.button("Buka Form Tambah SKU", key="btn_auth_tab3"):
            if pwd_t3 == ADMIN_PASSWORD:
                st.session_state.auth_tab3 = True
                st.success("Akses diterima!")
                st.rerun()
            else:
                st.error("Password salah!")
    else:
        st.success("🔓 Akses Admin Aktif (Tambah SKU)")
        sku_type = st.radio("Pilih Tipe SKU:", ["Bundling (BPO)", "Satuan (SYB)"], horizontal=True)
        is_bundling = "Bundling" in sku_type
        prefix = "BPO" if is_bundling else "SYB"
        
        suggested_sku = generate_next_sku(prefix)
        
        st.info(f"Saran Kode SKU Otomatis (Mengisi Urutan Kosong / Terbaru): **{suggested_sku}**")
        new_sku = st.text_input(
            "Kode SKU Utama*", 
            value=suggested_sku, 
            key=f"add_master_sku_{prefix}_{suggested_sku}_{f_ver}"
        ).strip().upper()
        
        if not is_bundling:
            new_satuan_name = st.text_input("Nama Produk Satuan*", value="", key=f"add_satuan_name_{f_ver}").strip()
            new_barcode = st.text_input("Barcode Produk", value="", key=f"add_satuan_barcode_{f_ver}").strip()
            
            if flash_t3:
                st.success(f"✅ {flash_t3}")
            
            if st.button("💾 Simpan SKU Satuan Baru", type="primary", use_container_width=True, key=f"btn_save_satuan_{f_ver}"):
                if not new_sku or not new_satuan_name:
                    st.error("Kode SKU Utama dan Nama Produk Satuan WAJIB diisi!")
                else:
                    try:
                        supabase.table("skus").upsert({
                            "sku_code": new_sku,
                            "display_name": new_satuan_name,
                            "barcode": new_barcode
                        }).execute()
                        
                        supabase.table("sku_components").delete().eq("parent_sku", new_sku).execute()
                        supabase.table("sku_components").insert([{
                            "parent_sku": new_sku,
                            "qty": 1,
                            "product_name": new_satuan_name,
                            "child_sku": new_sku,
                            "barcode": new_barcode
                        }]).execute()
                        
                        st.session_state["flash_msg_tab3"] = f"Berhasil menyimpan SKU Satuan '{new_sku}' ({new_satuan_name})!"
                        st.session_state["tab3_form_ver"] += 1
                        st.cache_data.clear()
                        st.rerun()
                    except Exception as e:
                        st.error(f"Gagal menyimpan data: {e}")
        else:
            new_variasi = st.text_input(
                "Nama Variasi (Opsional, contoh: AHA250+MICELLAR WATE)", 
                value="", 
                key=f"add_master_variasi_{f_ver}"
            ).strip()
            new_barcode = st.text_input(
                "Barcode Master (Opsional)", 
                value="", 
                key=f"add_master_barcode_{f_ver}"
            ).strip()
            
            st.markdown("---")
            st.subheader("📦 Komposisi Produk Bundling (Max 7 Item)")
            
            items_input = []
            with st.container(border=True):
                for i in range(1, 8):
                    is_req = "(Wajib)" if i == 1 else "(Opsional)"
                    st.write(f"**Produk {i} {is_req}:**")
                    
                    c_drop, c_btn = st.columns([5, 1])
                    with c_drop:
                        selected_prod = st.selectbox(
                            f"Pilih Produk Satuan {i} dari Database:", 
                            satuan_options, 
                            index=0,
                            key=f"add_drop_{i}_{f_ver}"
                        )
                    with c_btn:
                        st.write(" ")
                        st.write(" ")
                        def clear_add_slot(idx=i, ver=f_ver):
                            st.session_state[f"add_drop_{idx}_{ver}"] = "-- Pilih Produk Satuan --"
                            st.session_state[f"add_qty_{idx}_{ver}"] = 1
                        st.button("🗑️ Kosongkan", key=f"btn_clr_add_{i}_{f_ver}", on_click=clear_add_slot)

                    auto_sku = ""
                    auto_name = ""
                    auto_bc = ""
                    if selected_prod in satuan_mapping:
                        auto_sku = satuan_mapping[selected_prod]["sku"]
                        auto_name = satuan_mapping[selected_prod]["name"]
                        auto_bc = satuan_mapping[selected_prod]["barcode"]

                    c1, c2 = st.columns([1, 4])
                    with c1:
                        p_qty = st.number_input(f"QTY {i}", min_value=1, value=1, step=1, key=f"add_qty_{i}_{f_ver}")
                    with c2:
                        st.text_input(f"SKU Satuan {i} (Otomatis)", value=auto_sku, disabled=True, key=f"add_sku_dis_{i}_{auto_sku}_{f_ver}")

                    items_input.append({'qty': p_qty, 'sku': auto_sku, 'name': auto_name, 'barcode': auto_bc})
                    st.markdown("<hr style='margin: 5px 0;'>", unsafe_allow_html=True)
            
            auto_isi_produk = format_isi_produk(items_input)
            if auto_isi_produk:
                st.caption(f"Preview Kolom ISI PRODUK: **{auto_isi_produk}**")
            
            if flash_t3:
                st.success(f"✅ {flash_t3}")
            
            if st.button("💾 Simpan SKU Bundling Baru", type="primary", use_container_width=True, key=f"btn_save_bundling_{f_ver}"):
                if not new_sku or not items_input[0]['sku']:
                    st.error("Kode SKU Utama dan Produk 1 WAJIB dipilih!")
                else:
                    try:
                        if new_variasi:
                            final_display_name = f"{new_variasi} | {auto_isi_produk}"
                        else:
                            final_display_name = auto_isi_produk

                        supabase.table("skus").upsert({
                            "sku_code": new_sku,
                            "display_name": final_display_name,
                            "barcode": new_barcode
                        }).execute()
                        
                        supabase.table("sku_components").delete().eq("parent_sku", new_sku).execute()
                        
                        comps = []
                        for item in items_input:
                            if item['sku']:
                                comps.append({
                                    "parent_sku": new_sku,
                                    "qty": item['qty'],
                                    "product_name": item['name'] if item['name'] else item['sku'],
                                    "child_sku": item['sku'],
                                    "barcode": item['barcode']
                                })
                        
                        if comps:
                            supabase.table("sku_components").insert(comps).execute()
                        
                        st.session_state["flash_msg_tab3"] = f"Berhasil menyimpan SKU Bundling '{new_sku}' ke database!"
                        st.session_state["tab3_form_ver"] += 1
                        st.cache_data.clear()
                        st.rerun()
                    except Exception as e:
                        st.error(f"Gagal menyimpan data: {e}")

# --- TAB 4: EDIT & HAPUS SKU ---
with tab4:
    st.markdown("<span id='tab4-top-anchor'></span>", unsafe_allow_html=True)
    st.subheader("✏️ Edit / 🗑️ Hapus SKU")
    
    flash_t4 = st.session_state.pop("flash_msg_tab4", None)
    if flash_t4:
        st.success(f"✅ {flash_t4}")
        st.toast(flash_t4, icon="✅")
    
    if "auth_tab4" not in st.session_state:
        st.session_state.auth_tab4 = False

    if not st.session_state.auth_tab4:
        st.warning("🔒 Khusus Admin: Masukkan password untuk mengedit / menghapus SKU.")
        pwd_t4 = st.text_input("Password Admin (Edit/Hapus SKU):", type="password", key="pwd_tab4")
        if st.button("Buka Akses Edit & Hapus SKU", key="btn_auth_tab4"):
            if pwd_t4 == ADMIN_PASSWORD:
                st.session_state.auth_tab4 = True
                st.success("Akses diterima!")
                st.rerun()
            else:
                st.error("Password salah!")
    else:
        st.success("🔓 Akses Admin Aktif (Edit & Hapus SKU)")
        search_method = st.radio("Metode Cari SKU yang Mau Diolah:", ["Pilih dari Dropdown List", "Ketik Kode SKU"], horizontal=True)
        
        selected_sku = None
        
        if search_method == "Pilih dari Dropdown List":
            all_skus_list = get_all_skus_cached()
            if all_skus_list:
                sku_options = ["-- Pilih SKU --"] + [f"{item['sku_code']} - {item['display_name']}" for item in all_skus_list]
                choice = st.selectbox("Daftar SKU Terdaftar:", sku_options)
                if choice != "-- Pilih SKU --":
                    selected_sku = choice.split(" - ")[0]
        else:
            typed_sku = st.text_input("Ketik Kode SKU (misal: BPO01 atau SYB001):", "").strip().upper()
            if typed_sku:
                selected_sku = typed_sku

        if selected_sku:
            st.markdown("---")
            sku_res = supabase.table("skus").select("sku_code, display_name, barcode").eq("sku_code", selected_sku).execute()
            
            if not sku_res.data:
                st.error(f"SKU '{selected_sku}' tidak ditemukan di database.")
            else:
                sku_info = sku_res.data[0]
                comps_info = supabase.table("sku_components").select("*").eq("parent_sku", selected_sku).execute().data
                v_ex, i_ex = split_variasi_dan_isi(sku_info['display_name'])
                
                st.info(f"📌 **Detail SKU Terpilih:** {sku_info['sku_code']}")
                st.write(f"**Variasi:** {v_ex}")
                st.write(f"**Isi Produk:** {i_ex}")
                if sku_info.get('barcode'):
                    st.write(f"**Barcode:** {sku_info['barcode']}")
                
                st.write("**Komposisi Produk Eksisting:**")
                if comps_info:
                    df_ex = pd.DataFrame(comps_info)[['qty', 'child_sku', 'product_name', 'barcode']]
                    df_ex.columns = ['QTY', 'SKU Satuan', 'Nama Produk', 'Barcode']
                    st.table(df_ex)
                else:
                    st.write("*(Belum ada komponen)*")
                
                col_b1, col_b2 = st.columns(2)
                
                if f"show_edit_form_{selected_sku}" not in st.session_state:
                    st.session_state[f"show_edit_form_{selected_sku}"] = False
                if f"confirm_delete_{selected_sku}" not in st.session_state:
                    st.session_state[f"confirm_delete_{selected_sku}"] = False

                with col_b1:
                    if st.button("✏️ Edit SKU Ini", key=f"btn_open_edit_{selected_sku}", use_container_width=True):
                        st.session_state[f"show_edit_form_{selected_sku}"] = True
                        st.session_state[f"confirm_delete_{selected_sku}"] = False

                with col_b2:
                    if st.button("🗑️ Hapus SKU Ini", key=f"btn_open_del_{selected_sku}", type="secondary", use_container_width=True):
                        st.session_state[f"confirm_delete_{selected_sku}"] = True
                        st.session_state[f"show_edit_form_{selected_sku}"] = False

                if st.session_state.get(f"confirm_delete_{selected_sku}"):
                    st.warning(f"⚠️ Apakah kamu yakin ingin menghapus SKU **'{selected_sku}'** secara permanen?")
                    c_del1, c_del2 = st.columns(2)
                    with c_del1:
                        if st.button("🔴 Yakin, Hapus Permanen", key=f"btn_yes_delete_{selected_sku}", type="primary", use_container_width=True):
                            try:
                                supabase.table("sku_components").delete().eq("parent_sku", selected_sku).execute()
                                supabase.table("skus").delete().eq("sku_code", selected_sku).execute()
                                
                                st.session_state["flash_msg_tab4"] = f"Berhasil menghapus SKU '{selected_sku}' dari database!"
                                st.cache_data.clear()
                                st.session_state[f"confirm_delete_{selected_sku}"] = False
                                st.rerun()
                            except Exception as e:
                                st.error(f"Gagal menghapus SKU: {e}")
                    with c_del2:
                        if st.button("❌ Batal Hapus", key=f"btn_cancel_delete_{selected_sku}", use_container_width=True):
                            st.session_state[f"confirm_delete_{selected_sku}"] = False
                            st.rerun()

                if st.session_state.get(f"show_edit_form_{selected_sku}"):
                    st.markdown("---")
                    st.subheader(f"Form Edit SKU: {selected_sku}")
                    
                    edit_display_name = st.text_input("Variasi / Isi Produk*", value=sku_info.get('display_name') or "", key=f"edit_disp_{selected_sku}")
                    edit_barcode = st.text_input("Barcode Master", value=sku_info.get('barcode') or "", key=f"edit_bc_{selected_sku}")
                    
                    st.markdown("---")
                    st.write("**Edit Komposisi Produk (1 s/d 7):**")
                    
                    edit_items = []
                    with st.container(border=True):
                        for i in range(1, 8):
                            existing_comp = comps_info[i-1] if i <= len(comps_info) else {}
                            
                            st.write(f"**Produk {i}:**")
                            
                            c_drop_e, c_btn_e = st.columns([5, 1])
                            with c_drop_e:
                                default_idx = 0
                                ex_sku = str(existing_comp.get('child_sku') or "").strip().upper()
                                ex_name = str(existing_comp.get('product_name') or "").strip().upper()
                                
                                matched_label = label_by_sku.get(ex_sku) or label_by_name.get(ex_name)
                                if matched_label and matched_label in satuan_options:
                                    default_idx = satuan_options.index(matched_label)

                                selected_edit_prod = st.selectbox(
                                    f"Pilih / Ganti Produk Satuan {i}:", 
                                    satuan_options, 
                                    index=default_idx,
                                    key=f"edit_drop_{selected_sku}_{i}"
                                )
                            with c_btn_e:
                                st.write(" ")
                                st.write(" ")
                                def clear_edit_slot(s_code=selected_sku, idx=i):
                                    st.session_state[f"edit_drop_{s_code}_{idx}"] = "-- Pilih Produk Satuan --"
                                    st.session_state[f"e_qty_{s_code}_{idx}"] = 1
                                st.button("🗑️ Kosongkan", key=f"btn_clr_edit_{selected_sku}_{i}", on_click=clear_edit_slot)

                            e_auto_sku = ""
                            e_auto_name = ""
                            e_auto_bc = ""
                            if selected_edit_prod in satuan_mapping:
                                e_auto_sku = satuan_mapping[selected_edit_prod]["sku"]
                                e_auto_name = satuan_mapping[selected_edit_prod]["name"]
                                e_auto_bc = satuan_mapping[selected_edit_prod]["barcode"]

                            c1, c2 = st.columns([1, 4])
                            with c1:
                                e_qty = st.number_input(f"QTY {i}", min_value=1, value=int(existing_comp.get('qty', 1)), step=1, key=f"e_qty_{selected_sku}_{i}")
                            with c2:
                                st.text_input(f"SKU Satuan {i} (Otomatis)", value=e_auto_sku, disabled=True, key=f"e_sku_dis_{selected_sku}_{i}_{e_auto_sku}")

                            edit_items.append({'qty': e_qty, 'sku': e_auto_sku, 'name': e_auto_name, 'barcode': e_auto_bc})
                            st.markdown("<hr style='margin: 5px 0;'>", unsafe_allow_html=True)
                        
                    if st.button("💾 Simpan Perubahan Edit", type="primary", use_container_width=True, key=f"btn_save_edit_{selected_sku}"):
                        if not edit_display_name:
                            st.error("Variasi / Isi Produk tidak boleh kosong!")
                        else:
                            try:
                                supabase.table("skus").update({
                                    "display_name": edit_display_name,
                                    "barcode": edit_barcode
                                }).eq("sku_code", selected_sku).execute()
                                
                                supabase.table("sku_components").delete().eq("parent_sku", selected_sku).execute()
                                
                                new_comps = []
                                for item in edit_items:
                                    if item['sku']:
                                        new_comps.append({
                                            "parent_sku": selected_sku,
                                            "qty": item['qty'],
                                            "product_name": item['name'] if item['name'] else item['sku'],
                                            "child_sku": item['sku'],
                                            "barcode": item['barcode']
                                        })
                                
                                if new_comps:
                                    supabase.table("sku_components").insert(new_comps).execute()
                                    
                                st.session_state["flash_msg_tab4"] = f"Berhasil memperbarui SKU '{selected_sku}'!"
                                st.cache_data.clear()
                                st.session_state[f"show_edit_form_{selected_sku}"] = False
                                st.rerun()
                            except Exception as e:
                                st.error(f"Gagal memperbarui data: {e}")

# Pengunci permanen (position: fixed) untuk 1 set blok atas: Judul + Tab Menu + Seluruh Blok Pencarian Tab 1
components.html("""
<script>
(function() {
    const doc = window.parent.document;

    function lockFullTopSet() {
        const bgColor = window.parent.getComputedStyle(doc.body).backgroundColor || "#0e1117";
        const mainBlock = doc.querySelector('section[data-testid="stMain"] .block-container') || doc.querySelector('.block-container');
        if (!mainBlock) return;

        const rect = mainBlock.getBoundingClientRect();
        const topHeader = doc.querySelector('header[data-testid="stHeader"]');
        const headerH = topHeader ? topHeader.getBoundingClientRect().height : 46;

        let currentY = headerH;

        // 1. Kunci Judul Utama (position: fixed)
        const titleEl = doc.querySelector('h1');
        const titleBox = titleEl ? titleEl.closest('div[data-testid="stElementContainer"]') : null;
        if (titleBox) {
            titleBox.style.position = "fixed";
            titleBox.style.top = currentY + "px";
            titleBox.style.left = rect.left + "px";
            titleBox.style.width = rect.width + "px";
            titleBox.style.zIndex = "1002";
            titleBox.style.backgroundColor = bgColor;
            titleBox.style.paddingTop = "6px";
            titleBox.style.paddingBottom = "4px";
            currentY += titleBox.getBoundingClientRect().height;
        }

        // 2. Kunci Baris Tab Menu (position: fixed)
        const tabList = doc.querySelector('div[data-testid="stTabs"] div[role="tablist"]');
        if (tabList) {
            tabList.style.position = "fixed";
            tabList.style.top = currentY + "px";
            tabList.style.left = rect.left + "px";
            tabList.style.width = rect.width + "px";
            tabList.style.zIndex = "1001";
            tabList.style.backgroundColor = bgColor;
            tabList.style.paddingTop = "4px";
            tabList.style.paddingBottom = "4px";
            tabList.style.borderBottom = "1px solid #262730";
            currentY += tabList.getBoundingClientRect().height;
        }

        // Cek apakah Tab 1 ("Cari SKU") sedang aktif
        const firstTab = doc.querySelector('div[data-testid="stTabs"] button[role="tab"]');
        const isTab1Active = firstTab && firstTab.getAttribute("aria-selected") === "true";

        const anchor = doc.getElementById('fixed-tab1-header');
        const searchBlock = anchor ? anchor.closest('div[data-testid="stVerticalBlock"]') : null;
        const resultsAnchor = doc.getElementById('scrollable-tab1-results');
        const resultsBlock = resultsAnchor ? resultsAnchor.closest('div[data-testid="stVerticalBlock"]') : null;

        if (isTab1Active && searchBlock) {
            // 3. Kunci Seluruh Blok Pencarian Tab 1 + Banner Ditemukan (position: fixed)
            searchBlock.style.position = "fixed";
            searchBlock.style.top = currentY + "px";
            searchBlock.style.left = rect.left + "px";
            searchBlock.style.width = rect.width + "px";
            searchBlock.style.zIndex = "1000";
            searchBlock.style.backgroundColor = bgColor;
            searchBlock.style.paddingTop = "8px";
            searchBlock.style.paddingBottom = "12px";
            searchBlock.style.borderBottom = "1px solid #262730";
            currentY += searchBlock.getBoundingClientRect().height;

            // Beri jarak atas pada kartu hasil agar mulai tepat di bawah blok yang dikunci
            if (resultsBlock) {
                resultsBlock.style.marginTop = (currentY - headerH + 8) + "px";
            }
        } else {
            // Pada Tab 2, 3, 4: beri jarak atas agar konten mulai tepat di bawah Tab Menu
            ['tab2-top-anchor', 'tab3-top-anchor', 'tab4-top-anchor'].forEach(id => {
                const el = doc.getElementById(id);
                const blk = el ? el.closest('div[data-testid="stVerticalBlock"]') : null;
                if (blk) {
                    blk.style.marginTop = (currentY - headerH + 10) + "px";
                }
            });
        }
    }

    lockFullTopSet();
    const obs = new MutationObserver(lockFullTopSet);
    obs.observe(doc.body, { childList: true, subtree: true, attributes: true });
    window.parent.addEventListener('resize', lockFullTopSet);
    window.parent.addEventListener('scroll', lockFullTopSet, { passive: true });
})();
</script>
""", height=0, width=0)
