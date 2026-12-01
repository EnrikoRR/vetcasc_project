# VetCasc - Matplotlibi diagrammid (Tiina Soots)
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.colors import PowerNorm

matplotlib.use("Agg") # joonistab pildi akent avamata, muidu tekib Streamlitis viga

# ATC koodi kaks esimest tähte ja ravimirühma nimi
ravimirühmad = {
    "QA": "Seedekulgla ja ainevahetus",
    "QB": "Veri ja vereloomeorganid",
    "QC": "Kardiovaskulaarsüsteem",
    "QD": "Dermatoloogias kasutatavad ained",
    "QG": "Urogenitaalsüsteem ja suguhormoonid",
    "QH": "Süsteemsed hormoonpreparaadid, v.a suguhormoonid ja insuliinid",
    "QI": "Immunoloogilised ained",
    "QJ": "Infektsioonivastased ained süsteemseks kasutamiseks",
    "QL": "Kasvajavastased ja immunomoduleerivad ained",
    "QM": "Skeleti-lihassüsteem",
    "QN": "Närvisüsteem",
    "QP": "Parasiidivastased ained, insektitsiidid ja repellendid",
    "QR": "Hingamissüsteem",
    "QS": "Meeleelundid",
    "QV": "Varia",
}

def atc_heatmap(andmed, liikide_arv=8):
    arvud = {} # võti on (rühm, liik), väärtus on ravimite arv
    liikide_summad = {} # mitu ravimit on igal liigil kokku
    rühmad = []

    for i in range(len(andmed)): # iga rea jaoks tabelist
        liik = andmed["species"][i]
        rühm = andmed["atc_group"][i]
        arv = int(andmed["n"][i])
        arvud[(rühm, liik)] = arv
        if liik in liikide_summad:
            liikide_summad[liik] += arv
        else:
            liikide_summad[liik] = arv
        if rühm not in rühmad:
            rühmad.append(rühm)
    rühmad.sort()

    # suurima ravimite arvuga liigid
    liigid = sorted(liikide_summad, key=liikide_summad.get, reverse=True)
    liigid = liigid[:liikide_arv]

    tabel = []
    rühmade_nimed = []
    for rühm in rühmad: # iga rühm on üks rida
        rida = []
        for liik in liigid:
            if (rühm, liik) in arvud:
                rida.append(arvud[(rühm, liik)])
            else:
                rida.append(0) # selliseid ravimeid ei ole
        tabel.append(rida)
        rühmade_nimed.append(f"{rühm}  {ravimirühmad.get(rühm, '')}")

    fig, ax = plt.subplots(figsize=(10, 6.5), layout="constrained")
    # PowerNorm toob väikeste arvude erinevused paremini välja
    pilt = ax.imshow(tabel, cmap="Blues", norm=PowerNorm(0.5, vmin=0), aspect="auto")

    ax.set_xticks(range(len(liigid)), liigid)
    ax.set_yticks(range(len(rühmad)), rühmade_nimed)
    ax.xaxis.tick_top() # liigid üles
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)

    # arvud lahtritesse
    for i in range(len(rühmad)):
        for j in range(len(liigid)):
            if pilt.norm(tabel[i][j]) > 0.6: # tumedal taustal valge tekst
                värv = "white"
            else:
                värv = "black"
            ax.text(j, i, tabel[i][j], ha="center", va="center", color=värv)

    ax.set_title("Veterinaarravimite jagunemine loomaliigi ja ATC koodi järgi", loc="left", pad=14)
    return fig
