# VetCasc - Streamliti rakendus (Tiina Soots)
# Käivitamine: streamlit run app.py
# Enne peab olemas olema vetcasc.db (python build_db.py)
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import charts

kaust = Path(__file__).parent
andmebaasi_fail = kaust / "vetcasc.db"
humaanravimite_fail = kaust / "data" / "raw" / "hum_ravimid.csv"

veergude_nimed = {
    "name": "Nimetus",
    "atc": "ATC kood",
    "strength": "Tugevus",
    "form": "Ravimvorm",
    "route": "Manustamisviis",
    "rx": "Retseptiliik",
    "ma_holder": "Müügiloa hoidja",
    "liigid": "Loomaliigid",
    "package": "Pakend",
}

st.set_page_config(page_title="VetCasc", layout="wide")

# teeb andmebaasist päringu ja tagastab tabeli
def päring(sql, väärtused=()):
    ühendus = sqlite3.connect(andmebaasi_fail)
    tabel = pd.read_sql_query(sql, ühendus, params=väärtused)
    ühendus.close()
    return tabel

@st.cache_data
def leia_liigid():
    tabel = päring("SELECT DISTINCT species FROM vet_species ORDER BY species")
    return list(tabel["species"])

@st.cache_data
def leia_toimeained():
    tabel = päring("SELECT substance_key, display_name FROM substance ORDER BY display_name")
    toimeained = {} # võti on toimeaine nimi
    for i in range(len(tabel)):
        toimeained[tabel["display_name"][i]] = tabel["substance_key"][i]
    return toimeained

# Samal toimeainel on veterinaar- ja humaanravimina erinev ATC kood (QN02BE01 ja N02BE01),
# sellepärast otsin humaanravimeid toimeaine järgi.
# Ainult Q eemaldamisest ei piisa, sest näiteks buprenorfiin on QN02AE01 ja N07BC01.
@st.cache_data
def leia_vet_atc():
    tabel = päring("""
        SELECT DISTINCT p.atc, p.substance_key, s.display_name
        FROM vet_product p
        JOIN substance s ON s.substance_key = p.substance_key
        WHERE p.atc <> ''
        """)
    atc_tabel = []
    for i in range(len(tabel)):
        koodid = tabel["atc"][i].split(",") # ühel ravimil võib olla mitu koodi
        for kood in koodid:
            rida = [kood.strip(), tabel["display_name"][i], tabel["substance_key"][i]]
            if rida not in atc_tabel:
                atc_tabel.append(rida)
    atc_tabel.sort()
    return atc_tabel

# Humaanravimite ATC koode andmebaasis ei ole, need tulevad CSV failist
@st.cache_data
def leia_humaan_atc():
    humaan_koodid = {} # võti on ravimikaart, väärtus on ATC kood
    if humaanravimite_fail.exists():
        tabel = pd.read_csv(humaanravimite_fail, sep=";", encoding="utf-8-sig", dtype=str,
                            keep_default_na=False, index_col=False,
                            usecols=["Ravimikaart", "ATC kood"])
        for i in range(len(tabel)):
            ravimikaart = tabel["Ravimikaart"][i].strip()
            if ravimikaart not in humaan_koodid:
                humaan_koodid[ravimikaart] = tabel["ATC kood"][i].strip()
    return humaan_koodid

@st.cache_data
def leia_reserveeritud(toimeaine_võti):
    return päring("SELECT class, regulation FROM rule_reserved WHERE substance_key = ?",
                  (toimeaine_võti,))

# Kaskaadi 1. samm
def vet_samale_liigile(toimeaine_võti, liik):
    return päring("""
        SELECT DISTINCT p.name, p.atc, p.strength, p.form, p.route, p.rx, p.ma_holder
        FROM vet_product p
        JOIN vet_species s ON s.card_id = p.card_id
        WHERE p.substance_key = ? AND s.species = ?
        ORDER BY p.name
        """, (toimeaine_võti, liik))

# Kaskaadi 2. samm
def vet_teistele_liikidele(toimeaine_võti, liik):
    return päring("""
        SELECT p.name, p.atc, p.strength, p.form, p.route, p.rx, p.ma_holder, p.species_raw AS liigid
        FROM vet_product p
        WHERE p.substance_key = ?
          AND p.card_id NOT IN (SELECT card_id FROM vet_species WHERE species = ?)
        ORDER BY p.name
        """, (toimeaine_võti, liik))

# Kaskaadi 3. samm
def humaanravimid(toimeaine_võti):
    tabel = päring("""
        SELECT card_id, name, strength, form, route, rx, ma_holder
        FROM human_product WHERE substance_key = ? ORDER BY name
        """, (toimeaine_võti,))
    humaan_koodid = leia_humaan_atc()
    atc_koodid = []
    for ravimikaart in tabel["card_id"]:
        atc_koodid.append(humaan_koodid.get(ravimikaart, ""))
    tabel["atc"] = atc_koodid
    return tabel[["name", "atc", "strength", "form", "route", "rx", "ma_holder"]]

# Kaskaadi 4. samm
def ekstemporaalsed(toimeaine_võti):
    return päring("""
        SELECT name, form, route, package
        FROM extemp_product WHERE substance_key = ? ORDER BY name
        """, (toimeaine_võti,))

# Heatmapi andmed: ravimite arv liigi ja ATC rühma kaupa
@st.cache_data
def loe_atc_rühmad():
    return päring("""
        SELECT s.species, substr(p.atc, 1, 2) AS atc_group, COUNT(DISTINCT p.card_id) AS n
        FROM vet_product p
        JOIN vet_species s ON s.card_id = p.card_id
        GROUP BY s.species, atc_group
        """)

# 1. leht: ravimite otsing
def otsingu_leht():
    st.title("VetCasc – ravimikaskaadi abivahend")

    st.sidebar.header("Otsing")
    liik = st.sidebar.selectbox("Loomaliik", leia_liigid(), key="liik")
    otsingu_viis = st.sidebar.radio("Otsi", ["Toimeaine järgi", "ATC koodi järgi"], key="otsingu_viis")
    vet_atc = leia_vet_atc()

    if otsingu_viis == "ATC koodi järgi":
        valikud = []
        for rida in vet_atc:
            valikud.append(f"{rida[0]} – {rida[1]}")
        valik = st.sidebar.selectbox("Veterinaarne ATC kood", valikud, key="atc_kood")
        valitud_rida = vet_atc[valikud.index(valik)]
        toimeaine = valitud_rida[1]
        toimeaine_võti = valitud_rida[2] # edasi otsin toimeaine järgi
    else:
        toimeained = leia_toimeained()
        toimeaine = st.sidebar.selectbox("Toimeaine", list(toimeained), key="toimeaine")
        toimeaine_võti = toimeained[toimeaine]

    reserveeritud = leia_reserveeritud(toimeaine_võti)
    if len(reserveeritud) > 0:
        määrus = reserveeritud["regulation"][0]
        st.warning(f"⚠️ {toimeaine} on reserveeritud inimeste raviks ({määrus}). Kasutamine loomadel ei ole lubatud.")

    humaan_tabel = humaanravimid(toimeaine_võti)

    # kogun kokku toimeaine ATC koodid
    vet_koodid = []
    for rida in vet_atc:
        if rida[2] == toimeaine_võti:
            vet_koodid.append(rida[0])

    humaan_koodid = []
    for kood in humaan_tabel["atc"]:
        if kood != "" and kood not in humaan_koodid:
            humaan_koodid.append(kood)
    humaan_koodid.sort()

    if len(vet_koodid) == 0:
        vet_koodid.append("puudub")
    if len(humaan_koodid) == 0:
        humaan_koodid.append("puudub")

    st.write(f"**Toimeaine:** {toimeaine}")
    st.write(f"**ATC kood veterinaarravimitel:** {', '.join(vet_koodid)}")
    st.write(f"**ATC kood humaanravimitel:** {', '.join(humaan_koodid)}")

    pealkirjad = [
        f"1. Veterinaarravimid liigile: {liik}",
        "2. Veterinaarravimid teistele liikidele",
        "3. Humaanravimid",
        "4. Ekstemporaalsed ravimid",
    ]
    tabelid = [
        vet_samale_liigile(toimeaine_võti, liik),
        vet_teistele_liikidele(toimeaine_võti, liik),
        humaan_tabel,
        ekstemporaalsed(toimeaine_võti),
    ]

    for i in range(len(tabelid)):
        st.subheader(f"{pealkirjad[i]} ({len(tabelid[i])})")
        if len(tabelid[i]) == 0:
            st.caption("Vastavaid ravimeid ei leitud.")
        else:
            st.dataframe(tabelid[i], use_container_width=True, hide_index=True, column_config=veergude_nimed)

# 2. leht: heatmap, ei sõltu otsingust
def ülevaate_leht():
    st.title("Ülevaade: ravimirühmad ja loomaliigid")
    st.caption("Kehtiva müügiloaga veterinaarravimid, 8 suurima ravimite arvuga loomaliiki. Ei sõltu otsingu valikutest.")
    fig = charts.atc_heatmap(loe_atc_rühmad())
    veerg1, veerg2 = st.columns([3, 1]) # joonis on 3/4 lehe laiusest
    veerg1.pyplot(fig)
    plt.close(fig)

if not andmebaasi_fail.exists():
    st.error("Andmebaasi vetcasc.db ei leitud. Käivita enne: python build_db.py")
    st.stop()

# otsingu valikud jäävad alles, kui vahepeal teisel lehel käia
for nimi in ["liik", "otsingu_viis", "atc_kood", "toimeaine"]:
    if nimi in st.session_state:
        st.session_state[nimi] = st.session_state[nimi]

lehed = [
    st.Page(otsingu_leht, title="Ravimite otsing", url_path="otsing", default=True),
    st.Page(ülevaate_leht, title="Ülevaade", url_path="ulevaade"),
]
valitud_leht = st.navigation(lehed)
valitud_leht.run()
