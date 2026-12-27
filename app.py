# Contrôleur de factures, version Python (Streamlit)
# Même logique que index.html : on lit le texte d'une facture PDF, on cherche chaque
# mention obligatoire, on contrôle la cohérence des numéros et des montants, puis on
# affiche un score, les corrections à faire et des exports JSON et CSV.
#
# Lancer en local :  streamlit run app.py

import csv
import datetime
import io
import json
import re
import unicodedata

import streamlit as st
from pypdf import PdfReader


# ---------------------------------------------------------------------------
# 1. Les règles : la liste des mentions contrôlées (le cœur métier)
# ---------------------------------------------------------------------------

# Une date : 12/03/2027, 12-03-27 ou 1er mars 2027
D = (r"(?:\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}(?:er)?\s+(?:janvier|février|fevrier|mars|avril|mai|juin|"
     r"juillet|août|aout|septembre|octobre|novembre|décembre|decembre)\s+\d{4})")


def R(motif, options=0):
    """Fabrique un motif de recherche insensible aux majuscules."""
    return re.compile(motif, re.IGNORECASE | options)


CLASSIQUES = "Classiques"
REFORME = "Nouvelles mentions de la réforme"
DONNEES = "Données exigées pour la facture électronique"
ENTREPRISE = "Règles de votre entreprise"

# Chaque mention : id, groupe, libellé, type (req = obligatoire, cas = le cas échéant),
# motif de recherche (re) ou fonction (fn), et la correction à proposer (fix)
MENTIONS = [
    dict(id="date", g=CLASSIQUES, l="Date d'émission", t="req", re=R(D),
         fix="Ajouter la date d'émission de la facture."),
    dict(id="num", g=CLASSIQUES, l="Numéro de facture unique", t="req",
         re=R(r"(?:factur\w*\s*(?:n°|no\.?|num[ée]ro|#)|(?:avoir|acompte|note\s+de\s+cr[ée]dit)\s*(?:n°|num[ée]ro|#))"
              r"\s*:?\s*([A-Z0-9][\w\-/]{1,})"),
         fix="Ajouter un numéro unique suivant une séquence chronologique continue."),
    dict(id="type", g=CLASSIQUES, l="Type de document (facture, avoir, acompte)", t="req",
         re=R(r"\b(facture|avoir|note\s+de\s+cr[ée]dit|acompte)\b"),
         fix="Indiquer clairement le type de document : facture, avoir ou facture d'acompte."),
    dict(id="ref", g=CLASSIQUES, l="Référence de la facture d'origine (avoir, acompte déduit)", t="cas",
         fn=lambda x: x["ref"] is not None,
         fix="Obligatoire seulement sur un avoir, ou si un acompte déjà facturé est déduit."),
    dict(id="vend", g=CLASSIQUES, l="Identité et adresse du vendeur", t="req",
         re=R(r"\b\d{5}\s+[A-ZÀ-Ü][\wÀ-ü\- ]+"),
         fix="Indiquer la dénomination et l'adresse du vendeur."),
    dict(id="siren", g=CLASSIQUES, l="SIREN ou SIRET du vendeur", t="req",
         fn=lambda x: len(x["sirens"]) >= 1,
         fix="Indiquer le numéro SIREN (9 chiffres) du vendeur."),
    dict(id="forme", g=CLASSIQUES, l="Forme juridique et capital (sociétés)", t="req",
         re=R(r"\b(SASU|SAS|SARL|EURL|SA|SCI|SNC|SCOP)\b.*capital|capital.*\b(SASU|SAS|SARL|EURL|SA|SCI|SNC|SCOP)\b"
              r"|entrepreneur individuel|\bEI\b|micro-?entrepreneur|auto-?entrepreneur"),
         fix="Ajouter la forme juridique et le capital social (ou la mention EI)."),
    dict(id="tvav", g=CLASSIQUES, l="N° de TVA intracommunautaire du vendeur", t="req",
         re=R(r"\bFR\s?[0-9A-Z]{2}\s?\d{3}\s?\d{3}\s?\d{3}\b|293\s?B"),
         fix="Ajouter le numéro de TVA intracommunautaire (ou la mention art. 293 B du CGI)."),
    dict(id="cli", g=CLASSIQUES, l="Identité et adresse du client", t="req",
         re=R(r"(factur[ée]e?\s+à|client\s*:|destinataire|acheteur|adress[ée]e?\s+à)"),
         fix="Indiquer le nom et l'adresse du client."),
    dict(id="desi", g=CLASSIQUES, l="Désignation des produits ou services", t="req",
         re=R(r"d[ée]signation|description|libell[ée]|prestation|article"),
         fix="Décrire précisément chaque bien ou service."),
    dict(id="qpu", g=CLASSIQUES, l="Quantités et prix unitaires HT", t="req",
         re=R(r"(qt[ée]|quantit[ée]).*(prix unitaire|p\.?\s?u\.?|unitaire)|(prix unitaire|unitaire).*(qt[ée]|quantit[ée])",
              re.DOTALL),
         fix="Indiquer la quantité et le prix unitaire HT de chaque ligne."),
    dict(id="ltva", g=CLASSIQUES, l="Taux de TVA sur chaque ligne", t="req",
         fn=lambda x: bool(x["lignes"]) and all(l["taux"] is not None for l in x["lignes"]),
         fix="Indiquer le taux de TVA de chaque ligne du tableau."),
    dict(id="rem", g=CLASSIQUES, l="Remises et frais (montant et motif)", t="cas",
         fn=lambda x: bool(x["ajustements"]),
         fix="Obligatoire seulement si une remise ou des frais s'appliquent à toute la facture."),
    dict(id="tva", g=CLASSIQUES, l="Taux et montant de TVA", t="req",
         re=R(r"tva[^\n]{0,30}\d{1,2}(?:[.,]\d{1,2})?\s?%|\d{1,2}(?:[.,]\d{1,2})?\s?%[^\n]{0,20}tva|293\s?B"),
         fix="Indiquer le taux et le montant de TVA par taux."),
    dict(id="exo", g=CLASSIQUES, l="Motif d'exonération de TVA (si TVA à 0 %)", t="cas",
         re=R(r"293\s?B|autoliquidation|exon[ée]r|tva non applicable|art(?:icle)?\.?\s*(?:261|262|283)"),
         fix="Obligatoire seulement si une ligne n'est pas soumise à la TVA (taux 0 %)."),
    dict(id="tot", g=CLASSIQUES, l="Totaux HT et TTC", t="req",
         re=R(r"(total|montant)\s*h\.?t\.?.*(t\.?t\.?c|net à payer|total à payer)", re.DOTALL),
         fix="Indiquer le total HT et le total TTC."),
    dict(id="dprest", g=CLASSIQUES, l="Date de la vente ou de la prestation", t="req",
         re=R(r"(date\s+de\s+(la\s+)?(livraison|prestation|vente|r[ée]alisation|l'op[ée]ration)|livr[ée]e?\s+le"
              r"|r[ée]alis[ée]e?\s+le|p[ée]riode)"),
         fix="Indiquer la date de livraison ou de réalisation de la prestation."),
    dict(id="ech", g=CLASSIQUES, l="Date d'échéance du paiement", t="req",
         re=R(r"[ée]ch[ée]ance|payable|date limite de (paiement|r[èe]glement)|à r[ée]gler (avant|le)"),
         fix="Indiquer la date d'échéance du paiement."),
    dict(id="pen", g=CLASSIQUES, l="Pénalités de retard", t="req",
         re=R(r"p[ée]nalit[ée]s?\s+de\s+retard|int[ée]r[êe]ts?\s+de\s+retard"),
         fix="Indiquer le taux des pénalités de retard."),
    dict(id="ind", g=CLASSIQUES, l="Indemnité forfaitaire de 40 € (clients pros)", t="req",
         re=R(r"indemnit[ée]\s+forfaitaire|40\s?(€|euros)\s.*recouvrement"),
         fix="Ajouter : « Indemnité forfaitaire pour frais de recouvrement : 40 € »."),
    dict(id="esc", g=CLASSIQUES, l="Conditions d'escompte", t="req",
         re=R(r"escompte"),
         fix="Préciser les conditions d'escompte, ou « pas d'escompte pour paiement anticipé »."),
    dict(id="sirenc", g=REFORME, l="SIREN du client", t="req",
         fn=lambda x: len(x["sirens"]) >= 2,
         fix="Ajouter le SIREN du client (nouvelle mention obligatoire)."),
    dict(id="nat", g=REFORME, l="Nature de l'opération (biens, services ou mixte)", t="req",
         re=R(r"livraisons?\s+de\s+biens|prestations?\s+de\s+services?|op[ée]ration\s+mixte|biens\s+et\s+services"
              r"|nature\s+de\s+l'op[ée]ration|cat[ée]gorie\s+de\s+l'op[ée]ration"),
         fix="Préciser : livraison de biens, prestation de services, ou les deux."),
    dict(id="liv", g=REFORME, l="Adresse de livraison si différente", t="cas",
         re=R(r"adresse\s+de\s+livraison|livr[ée]e?\s+à|lieu\s+de\s+livraison"),
         fix="Obligatoire seulement si les biens sont livrés ailleurs qu'à l'adresse du client."),
    dict(id="deb", g=REFORME, l="Option pour la TVA sur les débits", t="cas",
         re=R(r"option\s+pour\s+le\s+paiement\s+de\s+la\s+taxe\s+d'apr[èe]s\s+les\s+d[ée]bits|tva\s+sur\s+les\s+d[ée]bits"),
         fix="Obligatoire seulement si le vendeur a opté pour la TVA sur les débits."),
    dict(id="tvac", g=DONNEES, l="N° de TVA intracommunautaire du client", t="req",
         fn=lambda x: x["tva_client"] is not None,
         fix="Ajouter le numéro de TVA intracommunautaire du client."),
    dict(id="pays", g=DONNEES, l="Pays du vendeur et du client", t="req",
         fn=lambda x: x["pays"] >= 1,
         fix="Indiquer le pays du vendeur et celui du client (par exemple « France »)."),
    dict(id="devise", g=DONNEES, l="Devise de la facture", t="req",
         re=R(r"€|\beuros?\b|\bEUR\b"),
         fix="Indiquer la devise de la facture (par exemple « EUR » ou le symbole €)."),
    dict(id="unite", g=DONNEES, l="Unité de mesure sur chaque ligne", t="cas",
         fn=lambda x: bool(x["lignes"]) and all(l["unite"] for l in x["lignes"]),
         fix="Exigée dans le fichier électronique, conseillée sur la facture : heure, jour, pièce, kg…"),
]

# Code de chaque donnée dans la norme européenne EN 16931 (fiche FNFE-MPE « Les données requises »)
CODES = {"date": "BT-2", "num": "BT-1", "type": "BT-3", "vend": "BT-27, BT-35", "siren": "BT-30", "forme": "BT-33",
         "tvav": "BT-31", "cli": "BT-44, BT-50", "desi": "BT-153", "qpu": "BT-129, BT-146", "tva": "BT-117, BT-119",
         "exo": "BT-120", "tot": "BT-109, BT-112", "dprest": "BT-72", "ech": "BT-9", "pen": "BT-22", "ind": "BT-22",
         "esc": "BT-22", "sirenc": "BT-47", "nat": "BT-23", "liv": "BT-75", "deb": "BT-8", "tvac": "BT-48",
         "pays": "BT-40, BT-55", "devise": "BT-5", "ref": "BT-25, BT-26", "ltva": "BT-152", "rem": "BG-20, BG-21",
         "unite": "BT-130"}

# Données essentielles (★) : pendant la période de transition, une facture déposée en PDF est convertie
# en données structurées ; la plateforme en extrait ces données et refuse la facture s'il en manque une
PLATEFORME = ["num", "date", "siren", "tvav", "sirenc", "tvac", "tva", "tot", "exo", "deb"]


# Données facultatives pour la loi, mais qu'une entreprise peut exiger (motif de refus par le client).
# « VALEUR » : ce qui doit suivre le libellé, sur la même ligne (une référence avec un chiffre, ou un texte)
VALEUR = {
    "ref": r"[ ]*(?:n°|no\.|num[ée]ro|r[ée]f(?:[ée]rence|\.)?|#)?[ ]*:?[ ]*(?=[A-Z0-9_\-/.]*\d)([A-Z0-9][A-Z0-9_\-/.]{2,})(?![\d ]*,\d)",
    "texte": r"[ ]*(?:n°[ ]*:?|:)[ ]*([A-Z0-9À-Ü][^\n|]*)",
    "motif": r"",
}
METIER = [
    # Commande et contrat
    dict(id="cmd", g="Commande et contrat", code="BT-13", l="N° de bon de commande",
         re=R(r"(?:bon[ ]+de[ ]+commande|(?<!ligne de )(?<!notre )\bcommande|\bBC\b|\bPO\b)(?:[ ]+(?:client|acheteur))?" + VALEUR["ref"])),
    dict(id="ctr", g="Commande et contrat", code="BT-12", l="N° de contrat",
         re=R(r"\bcontrat(?:[ ]+cadre)?" + VALEUR["ref"])),
    dict(id="prj", g="Commande et contrat", code="BT-11", l="Référence du projet ou du chantier",
         re=R(r"\b(?:projet|chantier|affaire)" + VALEUR["texte"])),
    dict(id="lot", g="Commande et contrat", code="BT-17", l="N° de marché, d'appel d'offres ou de lot",
         re=R(r"(?:appel[ ]+d'offres|\bmarch[ée](?:[ ]+public)?|\blot)" + VALEUR["texte"])),
    dict(id="cmdv", g="Commande et contrat", code="BT-14", l="N° de commande du vendeur",
         re=R(r"(?:commande[ ]+(?:interne|vendeur)|notre[ ]+commande|(?:ordre|n°)[ ]+de[ ]+vente)" + VALEUR["ref"])),
    # Service et comptabilité
    dict(id="svc", g="Service et comptabilité", code="BT-10", l="Référence acheteur ou code service",
         re=R(r"(?:code[ ]+service|service[ ]+(?:acheteur|destinataire)|r[ée]f(?:[ée]rence|\.)?[ ]+(?:acheteur|client)|votre[ ]+r[ée]f(?:[ée]rence|\.)?|v/r[ée]f\.?)" + VALEUR["texte"])),
    dict(id="cpt", g="Service et comptabilité", code="BT-19", l="Code comptable ou centre de coût",
         re=R(r"(?:(?:code|compte)[ ]+comptable|centre[ ]+de[ ]+co[ûu]ts?|imputation(?:[ ]+comptable)?|code[ ]+analytique)" + VALEUR["texte"])),
    dict(id="obj", g="Service et comptabilité", code="BT-18", l="Objet facturé (compteur, abonnement…)",
         re=R(r"(?:compteur|abonnement|point[ ]+de[ ]+livraison|\bPDL|\bPCE|objet[ ]+factur[ée])" + VALEUR["texte"])),
    # Livraison
    dict(id="bl", g="Livraison", code="BT-16", l="N° de bon de livraison",
         re=R(r"(?:bon[ ]+de[ ]+livraison|\bBL\b|avis[ ]+d'exp[ée]dition)" + VALEUR["ref"])),
    dict(id="br", g="Livraison", code="BT-15", l="N° de bon de réception",
         re=R(r"(?:(?:bon|avis|PV)[ ]+de[ ]+r[ée]ception|\bBR\b)" + VALEUR["ref"])),
    dict(id="cliv", g="Livraison", code="BT-70", l="Contact de livraison",
         re=R(r"(?:contact[ ]+(?:de[ ]+)?(?:la[ ]+)?livraison|destinataire[ ]+de[ ]+la[ ]+livraison|r[ée]ceptionnaire)" + VALEUR["texte"])),
    dict(id="per", g="Livraison", code="BT-73, BT-74", l="Période de facturation (début et fin)",
         re=R(r"\bdu[ ]+" + D + r"[ ]+au[ ]+" + D)),
    # Paiement
    dict(id="moy", g="Paiement", code="BT-81", l="Moyen de paiement",
         re=R(r"\b(?:virement|pr[ée]l[èe]vement|ch[èe]que|carte[ ]+(?:bancaire|bleue)|CB|LCR|lettre[ ]+de[ ]+change|esp[èe]ces)\b")),
    dict(id="iban", g="Paiement", code="BT-84", l="IBAN du compte à payer",
         re=R(r"IBAN[ ]*:?[ ]*([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?)\b")),
    dict(id="refp", g="Paiement", code="BT-83", l="Référence à rappeler au paiement",
         re=R(r"(?:r[ée]f(?:[ée]rence|\.)?[ ]+(?:de[ ]+(?:paiement|virement|r[èe]glement))|à[ ]+rappeler[^\n:]{0,30})" + VALEUR["texte"])),
    dict(id="benef", g="Paiement", code="BT-59", l="Bénéficiaire du paiement (affacturage)",
         re=R(r"(?:b[ée]n[ée]ficiaire[^\n:]{0,20}:[ ]*([^\s][^\n|]*)|affactur[^\n]*|subrog[^\n]*)")),
    # Contacts et adressage
    dict(id="ctv", g="Contacts et adressage", code="BT-41 à BT-43", l="Contact du vendeur",
         re=R(r"(?:(?:contact|interlocuteur)(?:[ ]+(?:commercial|vendeur))?[ ]*:[ ]*([^\s][^\n|]*)|t[ée]l(?:[ée]phone|\.)?[ ]*:?[ ]*(\+?\d[\d .]{8,}))")),
    dict(id="mailv", g="Contacts et adressage", code="BT-34", l="Adresse électronique du vendeur",
         fn=lambda x: x["mails"][0] if x["mails"] else ""),
    dict(id="mailc", g="Contacts et adressage", code="BT-49", l="Adresse électronique de l'acheteur",
         fn=lambda x: x["mails"][1] if len(x["mails"]) > 1 else ""),
    dict(id="rout", g="Contacts et adressage", code="BT-46", l="SIRET ou code de routage de l'acheteur",
         fn=lambda x: x["routage"]),
    # Lignes de la facture
    dict(id="art", g="Lignes de la facture", code="BT-155, BT-156", l="Référence des articles",
         re=R(r"(?:r[ée]f(?:[ée]rence|\.)?[ ]+(?:de[ ]+l')?(?:article|produit)|code[ ]+article|\bSKU\b)[^\n|]*")),
    dict(id="lcmd", g="Lignes de la facture", code="BT-132", l="N° de ligne de commande",
         re=R(r"(?:(?:ligne|poste)[ ]+de[ ]+commande|ligne[ ]+(?:BC|cde)|\bBC[ ]+ligne)[^\n|]*")),
    dict(id="lunit", g="Lignes de la facture", code="BT-130", l="Unité de mesure sur chaque ligne",
         fn=lambda x: x["unites"]),
]


# ---------------------------------------------------------------------------
# 2. Les contrôles de cohérence
# ---------------------------------------------------------------------------

def luhn(n):
    """Clé de contrôle d'un SIREN (algorithme de Luhn)."""
    s = 0
    for i, c in enumerate(reversed(n)):
        d = int(c)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        s += d
    return s % 10 == 0


def siren_valide(n):
    # La Poste (356000000) est une exception connue à la règle de Luhn
    return luhn(n) or n == "356000000"


def sirens_of(t):
    """Tous les numéros à 9 chiffres (SIREN, début de SIRET, cœur d'un n° de TVA), répartis en valides et invalides."""
    vus = {}  # un dict garde l'ordre d'apparition dans la facture
    for m in re.finditer(r"\b(\d{3})\s?(\d{3})\s?(\d{3})(?:\s?(\d{5}))?\b", t):
        vus[m[1] + m[2] + m[3]] = True
    for m in re.finditer(r"\bFR\s?[0-9A-Z]{2}\s?(\d{3})\s?(\d{3})\s?(\d{3})\b", t, re.IGNORECASE):
        vus[m[1] + m[2] + m[3]] = True
    tous = list(vus)
    return [n for n in tous if siren_valide(n)], [n for n in tous if not siren_valide(n)]


def tvas_of(t):
    """Les n° de TVA français, dans l'ordre (vendeur puis client), sous la forme (texte, clé juste ?).
    La clé se calcule à partir du SIREN : (12 + 3 × (SIREN mod 97)) mod 97."""
    vus = {}
    for m in re.finditer(r"\bFR\s?([0-9A-Z]{2})\s?(\d{3})\s?(\d{3})\s?(\d{3})\b", t, re.IGNORECASE):
        siren = m[2] + m[3] + m[4]
        juste = not m[1].isdigit() or int(m[1]) == (12 + 3 * (int(siren) % 97)) % 97
        vus.setdefault(siren, (m[0], juste))
    return list(vus.values())


# Un pays seul en fin de ligne (« France » ou « 64100 Bayonne, France »), pas dans un nom de rue
PAYS = R(r"(?:^|[,\-–]\s*)(France|Espagne|Belgique|Allemagne|Italie|Luxembourg|Suisse|Portugal|Pays-Bas|Monaco)[ .]*$",
         re.MULTILINE)


def montant(t, motif):
    """Montant lu sur une seule ligne, renvoyé tel qu'écrit sur la facture."""
    m = motif.search(t)
    return re.sub(r"\s+", " ", m[1]).strip() + " €" if m else ""


def nombre(s):
    """« 1 030,00 € » ou « 1.030,00 » → 1030.0 ; « -50,00 » → -50.0 ; renvoie None si illisible."""
    signe = -1 if (s or "").strip().startswith("-") else 1
    v = re.sub(r"[^\d.,]", "", s or "")
    if "," in v and "." in v:
        # Les deux séparateurs : le dernier est le séparateur décimal
        v = v.replace(".", "").replace(",", ".") if v.rfind(",") > v.rfind(".") else v.replace(",", "")
    elif "," in v:
        v = v.replace(",", ".")
    else:
        v = re.sub(r"\.(?=\d{3}(?:\D|$))", "", v)
    try:
        return signe * float(v)
    except ValueError:
        return None


def fmt(x):
    """1030.5 → « 1 030,50 »"""
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


MOIS = {"janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
        "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12}


def date_of(s, souple=False):
    """« 12/03/2027 » ou « 1er mars 2027 » → date ; None si la date n'existe pas (31/02/2027).
    En mode souple, une date impossible est ramenée au dernier jour du mois (31/02 → 28/02)."""
    m = re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", s)
    if m:
        j, mo, a = int(m[1]), int(m[2]), int(m[3])
    else:
        m = re.match(r"(\d{1,2})(?:er)?\s+(\S+)\s+(\d{4})", s)
        j, mo, a = int(m[1]), MOIS.get(m[2].lower(), 0), int(m[3])
    if a < 100:
        a += 2000
    while j > 0:
        try:
            return datetime.date(a, mo, j)
        except ValueError:
            if not souple or not 1 <= mo <= 12:
                return None
            j -= 1
    return None


# Une ligne du tableau : quantité, unité (facultative), prix unitaire, remise (facultative, en % ou en €),
# taux de TVA (facultatif), montant, en fin de ligne
MT = r"(?:-\s?)?(?:\d{1,3}(?:[ .]\d{3})+,\d{2}|\d+[.,]\d{2})"
PCT = r"-?\d{1,3}(?:[.,]\d{1,2})?\s?%"
UNITE = (r"heures?|h|demi-journ[ée]es?|journ[ée]es?|jours?|j|semaines?|mois|unit[ée]s?|u|pi[èe]ces?|pcs?|pce|lots?|forfaits?"
         r"|kg|g|tonnes?|t|litres?|l|m²|m³|m2|m3|ml|km|m|cartons?|bo[îi]tes?|palettes?|C62|DAY|HUR")
LIGNE = R(rf"(-?\d+(?:[.,]\d+)?)\s*\|?\s*(?:({UNITE})\.?(?![\wà-ü²³])\s*\|?\s*)?({MT})\s*€?\s*\|?\s*"
          rf"(?:({PCT}|{MT})\s*€?\s*\|?\s*)?(?:({PCT})\s*\|?\s*)?({MT})\s*€?\s*$")
PAS_UNE_LIGNE = R(r"\s*(total|tva|net|montant|sous-total)(?![a-zà-ü])")
MOT_REMISE = r"(?:remise|rabais|ristourne|r[ée]duction)s?(?![a-zà-ü])"


def lire_ligne(ligne, avec_remise):
    """Lit une ligne du tableau, ou renvoie None. Un même texte peut se lire de plusieurs façons
    (« module 1 1 325,00 ») : on garde la lecture dont le calcul tombe juste, s'il y en a une."""
    if PAS_UNE_LIGNE.match(ligne):
        return None
    lectures = []
    for pos in range(len(ligne)):
        if pos and ligne[pos - 1] not in " |":
            continue
        m = LIGNE.match(ligne, pos)
        if not m:
            continue
        q, pu, mt = nombre(m[1]), nombre(m[3]), nombre(m[6])
        pcts = [abs(nombre(g)) for g in (m[4], m[5]) if g and "%" in g]
        brut = abs(q * pu)
        # Les calculs possibles : (montant attendu, taux de TVA)
        calculs = [(brut, pcts[-1] if pcts else None)]
        if m[4] and "%" not in m[4]:  # remise en euros, sur la ligne ou par unité
            remise = abs(nombre(m[4]))
            calculs = [(brut - remise, calculs[0][1]), (brut - remise * abs(q), calculs[0][1])]
        elif avec_remise and len(pcts) == 2:  # remise en %, puis taux de TVA (ou l'inverse)
            calculs = [(brut * (1 - pcts[0] / 100), pcts[1]), (brut * (1 - pcts[1] / 100), pcts[0])] + calculs
        elif avec_remise and pcts:  # un seul % : le taux de TVA, sinon la remise
            calculs.append((brut * (1 - pcts[0] / 100), None))
        juste = next((c for c in calculs if abs(c[0] - abs(mt)) <= 0.05), None)
        attendu, taux = juste or calculs[0]
        lectures.append(dict(lib=ligne[:pos].strip(" |"), q=q, unite=m[2] or "", pu=pu, taux=taux, mt=mt,
                             brut=brut, attendu=attendu, juste=juste is not None))
    return next((l for l in lectures if l["juste"]), lectures[0] if lectures else None)


def lignes_of(t):
    """Les lignes du tableau de la facture."""
    avec_remise = R(MOT_REMISE).search(t) is not None
    return [l for l in (lire_ligne(x, avec_remise) for x in t.split("\n")) if l]


def ajustements_of(t):
    """Remises (en moins) et frais (en plus) qui portent sur toute la facture : (texte, montant)."""
    out = []
    for ligne in t.split("\n"):
        remise = R(r"\s*" + MOT_REMISE).match(ligne)
        frais = R(r"\s*(?:frais|port|emballage)(?![a-zà-ü])").match(ligne) and not R("recouvrement").search(ligne)
        montants = re.findall(MT, ligne)
        if (remise or frais) and montants and not lire_ligne(ligne, True):
            mt = abs(nombre(montants[-1]))
            out.append((ligne.strip(), -mt if remise else mt))
    return out


def type_of(t):
    """Type de document, lu dans son titre : facture, avoir ou facture d'acompte."""
    m = R(r"^\s*(facture\s+(?:d'|de\s+)?acompte|facture\s+d'avoir|note\s+de\s+cr[ée]dit|avoir(?=\s*(?:$|n°|num|#|:|-))"
          r"|facture(?!\s+(?:d'origine|initiale|rectifi|ant[ée]rieure))(?![a-zà-ü]))"
          r"|(facture\s+(?:d'|de\s+)?acompte|avoir|note\s+de\s+cr[ée]dit|facture)\s*(?:n°|num[ée]ro|#)", re.MULTILINE).search(t)
    titre = (m[1] or m[2]).lower() if m else ""
    if "acompte" in titre:
        return "Facture d'acompte"
    if "avoir" in titre or "note" in titre:
        return "Avoir"
    return "Facture" if titre else ""


def reference_of(t, numero):
    """La première facture citée autre que le document lui-même : (numéro, date ou vide), sinon None."""
    motif = R(r"factures?(?:\s+(?:d'origine|d'acompte|initiale|rectifi[ée]e|ant[ée]rieure)\s*:?\s*|[^\n]{0,30}?(?=n°|num[ée]ro|#))"
              r"(?:n°|num[ée]ro|#)?\s*:?\s*(?=[\w\-/]*\d)([A-Z0-9][\w\-/]*)([^\n]*)")
    for m in motif.finditer(t):
        if m[1] != numero:
            d = R(D).search(m[2])
            return m[1], d[0] if d else ""
    return None


def acomptes_of(t):
    """Les acomptes cités dans les totaux : (montants, déjà versés ?)."""
    montants, verse = [], False
    for ligne in t.split("\n"):
        m = R(rf"({MT})\s*€?\s*$").search(ligne)
        if (not m or PAS_UNE_LIGNE.match(ligne) or R(r"\s*(reste|solde)").match(ligne) or lire_ligne(ligne, True)
                or not R(r"acomptes?(?![a-zà-ü])|d[ée]j[àa]\s+(?:vers|r[ée]gl|pay)").search(ligne)):
            continue
        montants.append(abs(nombre(m[1])))
        verse = verse or m[1].startswith("-") or R(
            r"(?:vers[ée]|r[ée]gl[ée]|pay[ée])(?!r)|re[çc]u|d[ée]duit|d[ée]j[àa]").search(ligne) is not None
    return montants, verse


def compte(r):
    """Une mention compte dans le score si l'on sait qu'elle s'applique. « À vérifier » veut dire :
    le cas échéant, ou sans objet pour ce type de document."""
    return r["statut"] != "a_verifier"


def score_of(rows):
    """1 point par mention obligatoire présente, ½ point si douteuse."""
    req = [r for r in rows if compte(r)]
    pts = sum(1 if r["statut"] == "presente" else 0.5 if r["statut"] == "douteuse" else 0 for r in req)
    return round(100 * pts / len(req))


def plateforme_of(rows):
    """Verdict « dépôt sur une plateforme » : les données ★ qui s'appliquent sont-elles toutes là ?"""
    concernees = [r for r in rows if r["id"] in PLATEFORME and compte(r)]
    manquantes = [r["mention"] for r in concernees if r["statut"] == "absente"]
    douteuses = [r["mention"] for r in concernees if r["statut"] == "douteuse"]
    statut = "rejet" if manquantes else "a_verifier" if douteuses else "pret"
    return dict(statut=statut, manquantes=manquantes, douteuses=douteuses)


# ---------------------------------------------------------------------------
# 3. L'analyse d'un texte de facture
# ---------------------------------------------------------------------------

def regles_of(text, coches):
    """Les règles de l'entreprise cochées à l'étape 1. Elles ne comptent pas dans le score légal."""
    t = normalise(text)
    tableau = lignes_of(t)
    mails = list(dict.fromkeys(m.lower() for m in re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", t)))
    sirets = list(dict.fromkeys(re.sub(" ", "", m) for m in re.findall(r"\b\d{3} ?\d{3} ?\d{3} ?\d{5}\b", t)))
    code = R(r"code[ ]+(?:de[ ]+)?routage" + VALEUR["texte"]).search(t)
    x = dict(mails=mails, routage=code[1] if code else sirets[1] if len(sirets) > 1 else "",
             unites=", ".join(dict.fromkeys(l["unite"] for l in tableau)) if tableau and all(l["unite"] for l in tableau) else "")
    rows = []
    for m in METIER:
        if m["id"] not in coches:
            continue
        if "fn" in m:
            extrait = m["fn"](x)
        else:
            k = m["re"].search(t)
            extrait = (next((v for v in k.groups() if v), None) or k[0]).strip() if k else ""
        rows.append(dict(id=m["id"], code=m["code"], mention=m["l"], statut="presente" if extrait else "absente",
                         extrait=extrait[:80], conseil="" if extrait else "Votre entreprise l'exige : l'ajouter sur la facture."))
    return rows


def normalise(text):
    """Texte nettoyé : espaces, apostrophes et tirets ordinaires."""
    return re.sub(r"[  \t]", " ", text).replace("’", "'").replace("−", "-")


def analyse(text):
    t = normalise(text)
    sirens, invalides = sirens_of(t)
    type_doc = type_of(t)
    num = next(m for m in MENTIONS if m["id"] == "num")["re"].search(t)
    ref = reference_of(t, num[1] if num else "")

    # Montants : un nombre lu sur la même ligne que son libellé
    N = r"((?:-\s?)?\d[\d .,]*\d)"
    HT, FIN = r"h\.?t\.?", r"\s*:?\s*"
    # Avec une remise globale, la facture peut porter deux totaux HT : avant (brut) et après (net)
    ht_brut = montant(t, R(rf"(?:total|montant)\s*(?:brut\s*{HT}|{HT}\s*(?:brut|avant\s+remise))" + FIN + N))
    ht_net = montant(t, R(rf"(?:(?:total|montant)\s*(?:net\s*{HT}|{HT}\s*(?:net|apr[èe]s\s+remise))|net\s*(?:commercial|{HT}))"
                          + FIN + N))
    ht = montant(t, R(rf"(?:total|montant)\s*{HT}" + FIN + N))
    if ht_net:
        ht, ht_brut = ht_net, ht_brut or ht
    # Acompte : le net à payer est alors plus petit que le total TTC
    acomptes, verse = acomptes_of(t) if type_doc in ("Facture", "") else ([], False)
    net = montant(t, R(r"(?:(?:net|reste|solde|total)\s*à\s*(?:payer|r[ée]gler|rembourser))(?:\s*t\.?t\.?c\.?)?" + FIN + N))
    ttc = montant(t, R(r"total\s*t\.?t\.?c\.?" + FIN + N))
    n_net, n_ttc = nombre(net), nombre(ttc)
    deduit = bool(acomptes) and (verse or (None not in (n_net, n_ttc) and abs(n_ttc - n_net) > 0.05))
    if not ttc and not deduit:
        ttc, n_ttc = net, n_net

    # TVA : le total de TVA s'il existe, sinon la somme des lignes « TVA 20 % : … »
    # (sans les lignes d'acompte, qui rappellent parfois leur propre TVA)
    t_tva = "\n".join(l for l in t.split("\n") if not (acomptes and R("acompte").search(l)))
    tva = montant(t_tva, R(r"total\s+tva[^:\n]*:\s*" + N))
    # Les lignes « TVA 20 % : 206,00 » : (taux, montant)
    par_taux = [(nombre(m[1]), nombre(m[2]))
                for m in R(r"tva[^:\n]*?(\d{1,2}(?:[.,]\d{1,2})?)\s?%[^:\n]*:\s*" + N).finditer(t_tva)]
    if not tva:
        if par_taux:
            tva = fmt(sum(m or 0 for _, m in par_taux)) + " €"
        else:
            tva = montant(t_tva, R(r"tva[^:\n]*:\s*" + N))

    # Lignes du tableau : quantité × prix unitaire (moins la remise) doit donner le montant de la ligne
    tableau = lignes_of(t)
    ligne_fausse = next((l for l in tableau if not l["juste"]), None)

    # Totaux : HT + TVA = TTC. Si l'écart vient d'une remise ou de frais ajoutés après le total HT, on en tient compte
    ajustements = ajustements_of(t)
    ajust = sum(mt for _, mt in ajustements)
    n_ht, n_tva = nombre(ht), nombre(tva)
    base = n_ht
    ecart = ""
    if None not in (n_ht, n_tva, n_ttc):
        if abs(n_ht + n_tva - n_ttc) > 0.05:
            if ajustements and abs(n_ht + ajust + n_tva - n_ttc) <= 0.05:
                base = n_ht + ajust
            else:
                ecart = f"{ht} + {tva} ≠ {ttc}"
    # Net à payer = TTC - acompte (la facture peut citer chaque acompte, puis leur total)
    n_du = n_ttc if n_ttc is not None else n_ht + n_tva if None not in (n_ht, n_tva) else None
    net_faux = ""
    if deduit and None not in (n_du, n_net) and all(abs(n_du - a - n_net) > 0.05 for a in (sum(acomptes), max(acomptes))):
        net_faux = f"{fmt(n_du)} € - {fmt(sum(acomptes))} € ≠ {net}"
    # Remises et frais : total avant remise (ou somme des lignes) + frais - remises = total HT
    rem_fausse = ""
    if ajustements and n_ht is not None and base == n_ht and (ht_brut or tableau):
        avant = nombre(ht_brut) if ht_brut else sum(l["mt"] for l in tableau)
        # « Remise déjà déduite : 50,00 € » est une simple information, à ne pas déduire une 2e fois
        deja_incluse = abs(avant - n_ht) <= 0.05 and any(R("inclus|d[ée]duit|compris").search(a) for a, _ in ajustements)
        if not deja_incluse and abs(avant + ajust - n_ht) > 0.05:
            rem_fausse = f"{fmt(avant)} € {'+' if ajust >= 0 else '-'} {fmt(abs(ajust))} € ≠ {ht}"

    # Un taux à 0 % exige un motif d'exonération
    taux_zero = any(taux == 0 for taux, _ in par_taux) or any(l["taux"] == 0 for l in tableau)
    tvas = tvas_of(t)
    # En franchise de TVA (art. 293 B), le vendeur n'a pas de n° de TVA : le 1er numéro lu est celui du client
    franchise = re.search(r"293\s?B", t) is not None
    i_client = 0 if franchise else 1
    tva_client = tvas[i_client] if len(tvas) > i_client else None
    nb_pays = len(PAYS.findall(t))

    # TVA : taux × base doit donner le montant. Base = total HT s'il n'y a qu'un taux,
    # sinon la somme des lignes du tableau qui portent ce taux (sauf remise globale : sa répartition est inconnue)
    bases = {}
    if len(par_taux) == 1 and base is not None:
        bases = {par_taux[0][0]: base}
    elif not ajustements:
        for l in tableau:
            if l["taux"] is not None:
                bases[l["taux"]] = bases.get(l["taux"], 0) + l["mt"]
    tva_fausse = next((f"{f'{taux:g}'.replace('.', ',')} % de {fmt(bases[taux])} € = {fmt(bases[taux] * taux / 100)} €, "
                       f"et non {fmt(m)} €"
                       for taux, m in par_taux
                       if None not in (taux, m) and taux in bases and abs(bases[taux] * taux / 100 - m) > 0.1), None)

    # Dates : la date d'émission doit exister, l'échéance ne doit pas la précéder
    # (sur un avoir, la date de la facture d'origine peut être lue avant : on préfère la date annoncée comme telle)
    d_emission = R(r"(?:date\s+(?:d'[ée]mission|de\s+(?:la\s+)?facture|de\s+l'avoir)|[ée]mise?\s+le)[^\n]*?(" + D + ")").search(t)
    d_emission = d_emission[1] if d_emission else (R(D).search(t) or [""])[0]
    emission = date_of(d_emission) if d_emission else None
    d_echeance = R(r"[ée]ch[ée]ance[^\n]*?(" + D + ")").search(t)
    echeance = date_of(d_echeance[1]) if d_echeance else None
    emission_proche = date_of(d_emission, souple=True) if d_emission else None

    # Contrôles de cohérence : une mention trouvée mais suspecte devient « douteuse »
    def doute(mid, found):
        if mid == "siren" and not found and invalides:
            return invalides[0], f"Le numéro {invalides[0]} ne passe pas le contrôle de clé du SIREN : faute de frappe probable."
        if mid == "sirenc" and not found and len(sirens) + len(invalides) >= 2:
            vendeur = sirens[0] if sirens else invalides[0]  # le 1er numéro lu est celui du vendeur
            autre = next((n for n in invalides if n != vendeur), "")
            return autre, ("Un autre numéro à 9 chiffres ne passe pas le contrôle de clé du SIREN : "
                           "s'il s'agit du SIREN du client, il contient une erreur.")
        if mid == "tvav" and found and not franchise and tvas and not tvas[0][1]:
            return tvas[0][0], "La clé du numéro de TVA ne correspond pas au SIREN qui suit : vérifier le numéro."
        if mid == "tvac" and found and not tva_client[1]:
            return tva_client[0],"La clé du numéro de TVA du client ne correspond pas au SIREN qui suit : vérifier le numéro."
        if mid == "pays" and found and nb_pays < 2:
            return "", "Le pays n'apparaît qu'une fois : l'indiquer pour le vendeur et pour le client."
        if mid == "exo" and not found and taux_zero:
            return "", ("Une ligne est à 0 % de TVA sans motif : indiquer la raison, par exemple "
                        "« TVA non applicable, art. 293 B du CGI » ou « Autoliquidation »."), "absente"
        if mid == "tot" and found and ecart:
            return ecart, "Le total HT plus la TVA ne donne pas le total TTC : vérifier les calculs."
        if mid == "tot" and found and net_faux:
            return net_faux, "Le total TTC moins l'acompte ne donne pas le net à payer : vérifier les calculs."
        if mid == "ref" and not found and (type_doc == "Avoir" or deduit):
            return "", ("Un avoir doit citer la facture qu'il corrige : ajouter son numéro et sa date." if type_doc == "Avoir" else
                        "Un acompte est déduit : citer le numéro et la date de la facture d'acompte."), "absente"
        if mid == "ref" and found and not ref[1]:
            return ref[0], f"La facture {ref[0]} est citée sans sa date : ajouter la date."
        if mid == "rem" and found and rem_fausse:
            return rem_fausse, "Le total avant remise ou frais et le total HT ne concordent pas : vérifier les calculs."
        if mid == "ltva" and not found:
            if not tableau:
                return "", "Les lignes du tableau n'ont pas pu être lues : vérifier que chacune porte son taux.", "a_verifier"
            if franchise:
                return "", "Sans objet : le vendeur ne facture pas de TVA (art. 293 B).", "a_verifier"
            sans = next(l for l in tableau if l["taux"] is None)
            if len(par_taux) == 1 or any(l["taux"] is not None for l in tableau):
                return "", f"Ligne « {sans['lib'][:40]} » : ajouter le taux de TVA."
        if type_doc == "Avoir" and not found and mid in ("ech", "pen", "ind", "esc"):
            return "", "Sans objet en général sur un avoir : le client n'a rien à payer.", "a_verifier"
        if type_doc == "Facture d'acompte" and not found and mid == "dprest":
            return "", "Sur une facture d'acompte, indiquer la date de versement si elle est connue.", "a_verifier"
        if mid == "date" and found and d_emission and emission is None:
            return d_emission, f"La date {d_emission} n'existe pas : vérifier la date d'émission."
        if mid == "qpu" and found and ligne_fausse:
            l = ligne_fausse
            calcul = f"{l['q']:g} × {fmt(l['pu'])} €" + (" moins la remise" if l["attendu"] != l["brut"] else "")
            return (f"{calcul} ≠ {fmt(l['mt'])} €",
                    f"Ligne « {l['lib'][:40]} » : {calcul} = {fmt(l['attendu'])} €, et non {fmt(l['mt'])} €.")
        if mid == "tva" and found and tva_fausse:
            return tva_fausse, "Le montant de TVA ne correspond pas au taux appliqué : vérifier le calcul."
        if mid == "ech" and found and emission_proche and echeance and echeance < emission_proche:
            return d_echeance[1], f"L'échéance ({d_echeance[1]}) tombe avant la date d'émission ({d_emission})."
        return None

    x = {"sirens": sirens, "tva_client": tva_client, "pays": nb_pays, "ref": ref, "lignes": tableau,
         "ajustements": ajustements}
    # Ce qui a été trouvé, pour les mentions dont le motif de recherche ne suffit pas
    trouve = {"type": type_doc, "date": d_emission, "ref": " du ".join(filter(None, ref or ())),
              "rem": " ; ".join(a for a, _ in ajustements),
              "ltva": ", ".join(dict.fromkeys(f"{l['taux']:g} %".replace(".", ",") for l in tableau if l["taux"] is not None)),
              "unite": ", ".join(dict.fromkeys(l["unite"] for l in tableau if l["unite"]))}
    rows = []
    for m in MENTIONS:
        k = None if "fn" in m else m["re"].search(t)
        found = m["fn"](x) if "fn" in m else k is not None
        extrait = ""
        if k:
            extrait = (k[1] if m["id"] == "num" and k[1] else k[0]).split("\n")[0]
        if found and trouve.get(m["id"]):
            extrait = trouve[m["id"]]
        if m["id"] == "siren" and found:
            extrait = sirens[0]
        if m["id"] == "sirenc" and found:
            extrait = sirens[1]
        if m["id"] == "tvac" and found:
            extrait = tva_client[0]
        if m["id"] == "pays" and found:
            extrait = ", ".join(dict.fromkeys(p.capitalize() for p in PAYS.findall(t)))
        statut = "presente" if found else ("a_verifier" if m["t"] == "cas" else "absente")
        conseil = "" if found else m["fix"]
        d = doute(m["id"], found)
        if d:
            # Un 3e élément impose le statut (par défaut : douteuse)
            statut, extrait, conseil = (d[2] if len(d) > 2 else "douteuse"), d[0] or extrait, d[1]
        rows.append(dict(id=m["id"], code=CODES[m["id"]], plateforme=m["id"] in PLATEFORME, groupe=m["g"],
                         mention=m["l"], statut=statut, extrait=extrait[:80], conseil=conseil))

    champs = dict(
        numero=next(r["extrait"] for r in rows if r["id"] == "num"),
        type_document=type_doc,
        date=d_emission,
        siren_vendeur=sirens[0] if sirens else "",
        siren_client=sirens[1] if len(sirens) > 1 else "",
        total_ht=ht, tva=tva, total_ttc=ttc,
        acompte=fmt(sum(acomptes)) + " €" if deduit else "", net_a_payer=net,
    )
    return dict(mode="lecture du texte", score=score_of(rows), plateforme=plateforme_of(rows),
                champs=champs, mentions=rows)


def lire_pdf(fichier):
    """Texte des 5 premières pages ; None si le PDF n'a pas de texte (facture scannée)."""
    lecteur = PdfReader(fichier)
    texte = "\n".join((p.extract_text() or "") for p in lecteur.pages[:5])
    return texte if len(re.sub(r"\s", "", texte)) >= 30 else None


# ---------------------------------------------------------------------------
# 4. La facture d'exemple (fictive)
# ---------------------------------------------------------------------------

SAMPLE = """FACTURE N° F-2027-0142
Date d'émission : 12/03/2027
Atelier Txoko SAS au capital de 5 000 €
12 rue des Surfeurs, 64600 Anglet
SIRET 935 836 544 00014 - RCS Bayonne
TVA intracommunautaire : FR 38 935836544
Facturé à : Maison Etxe SARL
4 avenue de la Plage, 64200 Biarritz
Date de prestation : 10/03/2027
Désignation | Qté | Prix unitaire HT | Montant HT
Atelier cuisine équipe (demi-journée) | 1 | 850,00 | 850,00
Ingrédients et matériel | 12 | 15,00 | 180,00
Total HT : 1 030,00 €
TVA 20 % : 206,00 €
Total TTC : 1 236,00 €
Échéance : 11/04/2027 - paiement par virement
Pénalités de retard : 3 fois le taux d'intérêt légal
Pas d'escompte pour paiement anticipé"""


# ---------------------------------------------------------------------------
# 5. Les exports
# ---------------------------------------------------------------------------

LBL = {"presente": "✅ Présente", "absente": "❌ Absente", "a_verifier": "🔎 À vérifier", "douteuse": "⚠️ Douteuse"}
FLD = {"type_document": "Type", "numero": "Numéro", "date": "Date", "siren_vendeur": "SIREN vendeur", "siren_client": "SIREN client",
       "total_ht": "Total HT", "tva": "TVA", "total_ttc": "Total TTC",
       "acompte": "Acompte déduit", "net_a_payer": "Net à payer"}


def verdict_plateforme(p):
    """Phrase affichée pour le verdict « dépôt sur une plateforme »."""
    if p["statut"] == "rejet":
        return "Serait rejetée par la plateforme, car il manque : " + ", ".join(p["manquantes"]) + "."
    if p["statut"] == "a_verifier":
        return "À vérifier avant le dépôt : " + ", ".join(p["douteuses"]) + "."
    return "Prête pour le dépôt : les données essentielles (★) sont présentes."


# Version courte, pour l'écran : le détail des données en cause est dans la liste des corrections
PLATEFORME_COURT = {"rejet": "❌ serait rejetée", "a_verifier": "⚠️ à vérifier", "pret": "✅ prête"}


def message_correction(champs, todo):
    """Message à envoyer à la personne qui fait les factures."""
    facture = " ".join(filter(None, ["la facture", champs.get("numero"), champs.get("date") and "du " + champs["date"]]))
    points = "\n".join(f"- {r['mention']} : {r['conseil']}" for r in todo)
    return f"Bonjour,\n\nVoici les points à corriger sur {facture} :\n{points}\n\nMerci de m'envoyer la version corrigée."


def to_csv(res):
    """CSV au séparateur « ; », encodé pour s'ouvrir correctement dans Excel."""
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", quoting=csv.QUOTE_ALL)
    w.writerow(["Groupe", "Code EN 16931", "Libellé", "Statut", "Valeur trouvée", "Correction à faire"])
    w.writerow(["Synthèse", "", "Score de conformité", "", f"{res['score']} %", ""])
    w.writerow(["Synthèse", "", "Dépôt sur une plateforme", "", verdict_plateforme(res["plateforme"]), ""])
    w.writerow(["Synthèse", "", "Méthode", "", res["mode"], ""])
    for k, l in FLD.items():
        w.writerow(["Données extraites", "", l, "", res["champs"].get(k, ""), ""])
    for r in res["mentions"]:
        w.writerow([r["groupe"], r["code"] + (" ★" if r["plateforme"] else ""), r["mention"],
                    LBL[r["statut"]].split(" ", 1)[1], r["extrait"], r["conseil"]])
    for r in res.get("regles", []):
        w.writerow([ENTREPRISE, r["code"], r["mention"], LBL[r["statut"]].split(" ", 1)[1], r["extrait"], r["conseil"]])
    return sortie.getvalue().encode("utf-8-sig")


# ---------------------------------------------------------------------------
# Le fichier clients (onglet 4) : les mêmes règles que dans index.html
# ---------------------------------------------------------------------------

# Les titres de colonnes reconnus (sans accents, espaces ni ponctuation)
COLONNES = {
    "nom": ["nom", "nomclient", "client", "raisonsociale", "societe", "denomination"],
    "siren": ["siren", "siret", "sirensiret", "nsiren", "numerosiren", "numerosiret"],
    "tva": ["tva", "ntva", "numtva", "numerotva", "tvaintracommunautaire", "ntvaintracommunautaire"],
    "adresse": ["adresse", "adresse1", "rue"],
    "cp": ["codepostal", "cp"],
    "ville": ["ville", "commune"],
    "pays": ["pays", "country"],
    "type": ["type", "typeclient"],
}
NOMS_COLONNES = {"siren": "SIREN", "tva": "n° de TVA", "adresse": "adresse", "cp": "code postal",
                 "ville": "ville", "pays": "pays"}
EXEMPLE_CLIENTS = """nom;siren;tva;adresse;code postal;ville;pays
Atelier Arraina;868 076 910;FR 59 868 076 910;12 rue des Halles;64200;Biarritz;France
Ttipia Conseil;867 562 241;FR 01 867 562 241;3 avenue Foch;64100;Bayonne;France
Menuiserie Oihana;;FR 21 873 377 915;8 chemin du Port;64500;Ciboure;France
Boulangerie Lur;926 513 806;FR 25 926 513 805;1 place du Marché;64250;Espelette;France
Garage Hegoalde;905 772 141;FR 83 791 344 971;;6400;Pau;France
Studio Itsaso;791 344 971;;5 quai de la Nive;64100;Bayonne;
Atelier Arraina SARL;868 076 910;FR 59 868 076 910;12 rue des Halles;64200;Biarritz;France
Casa Miramar;;;Calle Mayor 4;20001;Donostia;Espagne
"""


def cle(texte):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", texte).lower())


def lire_csv(texte):
    """Lignes du fichier ; le séparateur (« ; », tabulation ou « , ») est deviné sur la première ligne."""
    premiere = texte.split("\n", 1)[0]
    separateur = max(";\t,", key=premiere.count)
    return list(csv.reader(io.StringIO(texte), delimiter=separateur))


def analyse_clients(texte):
    """Contrôle chaque client : SIREN, n° de TVA, adresse, pays, doublons. Ne modifie rien."""
    tableau = lire_csv(texte)
    titres = tableau[0] if tableau else []
    colonnes = {}
    for i, titre in enumerate(titres):
        for nom, variantes in COLONNES.items():
            if cle(titre) in variantes:
                colonnes.setdefault(nom, i)
    lignes, vus = [], {}
    for n, valeurs in enumerate(tableau[1:], 2):
        if "nom" not in colonnes or not any(v.strip() for v in valeurs):
            continue

        def lu(champ):  # None : la colonne n'existe pas, le champ n'est pas contrôlé
            i = colonnes.get(champ)
            return None if i is None else (valeurs[i].strip() if i < len(valeurs) else "")

        erreurs, alertes = [], []
        nom, pays, cp = lu("nom"), lu("pays"), lu("cp")
        francais = cle(pays or "") in ("", "france", "fr")
        particulier = "particulier" in cle(lu("type") or "")
        siren = None if lu("siren") is None else re.sub(r"[\s.\-]", "", lu("siren"))
        complet = bool(siren and re.fullmatch(r"[0-9]{9}|[0-9]{14}", siren))
        if not nom:
            erreurs.append("Nom du client manquant")
        if pays == "":
            erreurs.append("Pays manquant")
        if francais and not particulier:
            if siren == "":
                erreurs.append("SIREN manquant")
            elif siren and not complet:
                erreurs.append("SIREN illisible : 9 chiffres attendus (14 pour un SIRET)")
            elif siren and not siren_valide(siren[:9]):
                erreurs.append("SIREN faux : la clé de contrôle ne correspond pas")
            numero = None if lu("tva") is None else re.sub(r"[\s.\-]", "", lu("tva")).upper()
            if numero == "":
                alertes.append("N° de TVA manquant")
            elif numero is not None:
                if not re.fullmatch(r"FR[0-9A-Z]{2}[0-9]{9}", numero):
                    erreurs.append("N° de TVA mal écrit : FR, 2 caractères puis 9 chiffres")
                elif complet and numero[4:] != siren[:9]:
                    erreurs.append("Le n° de TVA ne contient pas le même SIREN")
                elif re.fullmatch(r"[0-9]{2}", numero[2:4]) and int(numero[2:4]) != (12 + 3 * (int(numero[4:]) % 97)) % 97:
                    erreurs.append("N° de TVA faux : la clé ne correspond pas au SIREN")
        vides = [NOMS_COLONNES[c] for c in ("adresse", "cp", "ville") if lu(c) == ""]
        if vides:
            erreurs.append("Adresse incomplète, il manque : " + ", ".join(vides))
        if francais and cp and not re.fullmatch(r"[0-9]{5}", cp):
            alertes.append("Code postal à vérifier : 5 chiffres attendus (Excel efface parfois le 0 du début)")
        reperes = ["s:" + siren] if complet else []
        if nom:
            reperes.append("n:" + cle(nom) + "|" + cle(cp or ""))
        premier = next((vus[r] for r in reperes if r in vus), None)
        if premier:
            alertes.append(f"Doublon probable de la ligne {premier}")
        for r in reperes:
            vus.setdefault(r, n)
        lignes.append(dict(n=n, nom=nom, valeurs=valeurs, erreurs=erreurs, alertes=alertes))
    manquantes = [libelle for champ, libelle in NOMS_COLONNES.items() if champ not in colonnes]
    return dict(titres=titres, lignes=lignes, manquantes=manquantes, nom_trouve="nom" in colonnes)


def csv_clients(res):
    """Les seules lignes à reprendre, avec leurs colonnes d'origine, pour Excel."""
    def sur(valeur):  # empêche Excel d'exécuter une cellule qui commence comme une formule
        return "'" + valeur if valeur[:1] in ("=", "+", "-", "@", "\t") else valeur

    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";", quoting=csv.QUOTE_ALL)
    w.writerow(["Ligne", "À corriger", "À vérifier"] + [sur(t) for t in res["titres"]])
    for l in res["lignes"]:
        if l["erreurs"] or l["alertes"]:
            w.writerow([l["n"], " / ".join(l["erreurs"]), " / ".join(l["alertes"])] + [sur(v) for v in l["valeurs"]])
    return sortie.getvalue().encode("utf-8-sig")


# ---------------------------------------------------------------------------
# 6. L'interface
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Contrôleur de factures", page_icon="🧾", layout="centered")
# Ce que le fichier de réglages ne permet pas : blocs sur fond blanc, cases à cocher plus visibles, grands compteurs (onglet 4)
st.html("""<style>
[class*="st-key-bloc_"], [data-testid="stExpander"] details {background: light-dark(#fff, #221f1c)}
[data-testid="stCheckbox"] label:not(:has(input:checked)) > div:first-of-type {border-color: light-dark(#7d766d, #8d857b)}
.st-key-bloc_clients_compte [data-testid="stMetricValue"] {font-size: 2.5rem}
</style>""")


# Contenu de l'onglet « Comprendre la réforme » (vérifié sur les sites officiels le 27/12/2026)
ECHEANCE = datetime.date(2027, 9, 1)  # émission obligatoire pour les PME, TPE et micro-entreprises

CALENDRIER = """
| Date | Grandes entreprises et ETI (entreprises de taille intermédiaire) | PME, TPE et micro-entreprises |
|---|---|---|
| **1er septembre 2026** (passé) | Recevoir et émettre | Recevoir |
| **1er septembre 2027** | Recevoir et émettre | Recevoir **et émettre** |
"""

CHANGEMENTS = """
- **Un PDF envoyé par e-mail ne suffira plus.** Une facture électronique contient des données que les logiciels lisent seuls (formats Factur-X, UBL ou CII).
- **Une plateforme agréée devient obligatoire.** C'est un prestataire immatriculé par l'administration, qui envoie et reçoit vos factures.
- **4 nouvelles mentions :** le SIREN du client, l'adresse de livraison si elle est différente, la nature des opérations (biens, services ou les deux) et, le cas échéant, l'option pour le paiement de la TVA d'après les débits.
- **Des ventes à déclarer (« e-reporting ») :** pour les clients particuliers ou étrangers, les données sont transmises à l'administration.
- **Refus ou rejet :** une facture peut être refusée par votre client, ou rejetée par la plateforme si une donnée essentielle manque ou est fausse.
"""

SANCTIONS = """
| Manquement | Amende |
|---|---|
| Facture non émise au format électronique | 50 € par facture (15 000 € maximum par an) |
| Données de ventes ou de paiement non transmises | 500 € par transmission (15 000 € maximum par an) |
| Pas de plateforme agréée pour recevoir | Mise en demeure de 3 mois, puis 500 €, puis 1 000 € tous les 3 mois |
| Mention manquante ou fausse sur une facture | 15 € par erreur (25 % du montant de la facture maximum) |
| Règles de facturation entre professionnels non respectées | Jusqu'à 75 000 € (entreprise individuelle) ou 375 000 € (société), le double en cas de récidive |
"""

ACTIONS = [
    "**Ma plateforme :** choisir une plateforme agréée pour recevoir mes factures (obligatoire depuis septembre 2026), puis pour les émettre (septembre 2027)",
    "**Mon logiciel :** vérifier que mon logiciel de facturation est relié à cette plateforme",
    "**Mon modèle de facture :** ajouter les 4 nouvelles mentions, puis tester une facture (onglet 3)",
    "**Mes données clients :** vérifier la qualité de mon référentiel : SIREN, n° de TVA et adresses (onglet 4)",
]


# Les champs obligatoires, rangés par thème : (champ, explication, repère)
CHAMPS = [
    ("La facture elle-même", [
        ("Date d'émission", "Le jour où la facture est établie.", ""),
        ("Numéro de facture unique", "Il suit une série continue, sans trou ni doublon.", ""),
        ("Type de document", "Facture, avoir ou facture d'acompte.", ""),
        ("Facture d'origine", "Sur un avoir, ou si un acompte est déduit : son numéro et sa date.", ""),
    ]),
    ("Vous et votre client", [
        ("Votre identité", "Nom, adresse, SIREN ou SIRET, et forme juridique avec capital pour une société (ou « EI »).", ""),
        ("Votre client", "Nom et adresse (un particulier peut s'opposer à l'indication de son adresse).", ""),
        ("SIREN du client", "Les 9 chiffres qui identifient votre client professionnel.", "new"),
        ("Numéros de TVA", "Le vôtre, et celui du client professionnel s'il doit la TVA. Pas exigés jusqu'à 150 € hors taxes.", ""),
        ("Adresse de facturation", "Si elle est différente de celle du siège.", ""),
        ("Adresse de livraison", "Si les biens sont livrés ailleurs qu'à l'adresse du client.", "new"),
        ("Numéro de bon de commande", "Si votre client en a établi un.", ""),
        ("Pays du vendeur et du client", "Indispensable pour acheminer la facture.", "elec"),
    ]),
    ("Ce que vous vendez", [
        ("Désignation", "Chaque bien ou service, décrit précisément.", ""),
        ("Quantité et prix unitaire hors taxes", "Pour chaque ligne.", ""),
        ("Unité de mesure", "Heure, jour, pièce, kg…", "elec"),
        ("Nature de l'opération", "Livraison de biens, prestation de services, ou les deux.", "new"),
        ("Date de la vente ou de la prestation", "Le jour de la livraison ou de la fin du travail.", ""),
    ]),
    ("Les prix et la TVA", [
        ("Taux de TVA", "Sur chaque ligne, puis le montant de TVA pour chaque taux.", ""),
        ("Exonération de TVA", "Le motif, par exemple « TVA non applicable, art. 293 B du CGI » en franchise.", ""),
        ("TVA sur les débits", "La mention de l'option, si vous l'avez choisie.", "new"),
        ("Remises et frais", "Leur montant et leur motif.", ""),
        ("Totaux", "Le total hors taxes et le total toutes taxes comprises.", ""),
        ("Devise", "Par exemple € ou EUR.", "elec"),
    ]),
    ("Le paiement", [
        ("Date d'échéance", "Le jour limite pour payer.", ""),
        ("Escompte", "La réduction pour paiement anticipé, ou la mention qu'il n'y en a pas.", ""),
        ("Pénalités de retard", "Leur taux.", ""),
        ("Indemnité de 40 €", "Pour frais de recouvrement, quand le client est un professionnel.", ""),
    ]),
]
REPERES = {"": "", "new": " 🆕 **Nouveau**", "elec": " :gray[(fichier électronique)]"}


DONNEES_PROPRES = """
**Avec la facture électronique, ce sont des logiciels qui lisent vos données, pas une personne.** Une erreur qu'un client corrigeait de tête peut maintenant bloquer la facture.

- **Un SIREN faux ou absent :** la facture peut être rejetée, ou partir vers la mauvaise entreprise.
- **Un doublon dans le fichier clients :** on corrige une fiche, et on facture avec l'autre.
- **Une facture bloquée :** c'est un paiement qui prend du retard.

**L'adresse de routage, c'est l'adresse de livraison de la facture.** Son nom officiel est « adresse électronique de facturation ». Ce n'est pas un e-mail : elle est construite à partir du SIREN du client. Elle indique à votre plateforme où déposer la facture.

- **Un client peut en avoir plusieurs**, par exemple une par établissement ou par service. Demandez-lui laquelle utiliser.
- **Où la trouver ?** Dans l'[annuaire officiel de la facturation électronique](https://facturation.chorus-pro.gouv.fr/annuaire/#/), gratuit et sans compte.
- **Quand s'en occuper ?** Avant le 1er septembre 2027, en même temps que le nettoyage de votre fichier clients (onglet 4).
"""

FONCTIONNEMENT = """
1. **Vous déposez une facture** en PDF (onglet 3). L'outil en lit le texte. Une facture scannée, qui n'est qu'une image, n'est pas lue.
2. **Il cherche 29 mentions**, à partir de mots-clés comme « SIREN » ou « Date d'échéance ».
3. **Il vérifie que les valeurs sont cohérentes :** numéros SIREN et de TVA bien formés, calculs justes, dates possibles.
4. **Il donne un score :** 1 point par mention présente, ½ point si elle est douteuse, 0 si elle est absente. Ce qui ne s'applique pas à votre facture ne compte pas.
5. **Il prépare un message** avec les points à corriger que vous gardez cochés.

L'onglet 4 suit la même logique pour votre fichier clients, ligne par ligne.

**Aucune IA n'intervient : ce sont des règles fixes.** La même facture donne donc toujours le même résultat. L'outil peut se tromper sur une présentation inhabituelle, et il ne vérifie pas qu'une entreprise existe.
"""

CONSERVATION = """
**Non, l'outil n'enregistre ni vos factures ni votre fichier clients.**

- **Pendant l'analyse :** le fichier est gardé en mémoire, le temps de votre visite. Il n'est copié dans aucune base de données et n'est transmis à aucune IA.
- **Pour l'effacer :** cliquez sur la croix à côté du fichier, ou fermez la page.
- **Vos Paramètres :** seules les cases cochées sont gardées, dans l'adresse de la page.
- **Si vous utilisez l'outil en ligne :** votre fichier passe par le serveur de l'hébergeur pour être analysé. Par prudence, essayez d'abord avec l'exemple, ou masquez les informations confidentielles.
"""


def comprendre_la_reforme():
    st.header("Comprendre la réforme", anchor=False)
    jours = (ECHEANCE - datetime.date.today()).days
    if jours > 0:
        st.markdown(f"### ⏳ Vous êtes une TPE ou PME : plus que {jours} jours avant le 1er septembre 2027")
    else:
        st.markdown("### L'obligation d'émettre des factures électroniques est en vigueur")
    st.write("Cliquez sur une question pour afficher la réponse.")
    with st.expander("📅 Quand vais-je être soumis à la réforme ?"):
        st.markdown(CALENDRIER)
        st.caption("Sont concernées les entreprises établies en France et assujetties à la TVA, "
                   "y compris en franchise de TVA.")
    with st.expander("🧾 Quels sont les champs obligatoires sur mes factures ?"):
        st.caption("🆕 : nouveau avec la réforme, à ajouter au plus tard le 1er septembre 2027. « Fichier électronique » : donnée demandée par le format de la facture électronique.")
        for theme, champs in CHAMPS:
            st.markdown(f"#### {theme}")
            st.markdown("\n".join(f"- **{nom}**{REPERES[repere]} : {texte}" for nom, texte, repere in champs))
    with st.expander("🔄 Qu'est-ce qui change pour moi ?"):
        st.markdown(CHANGEMENTS)
    with st.expander("📬 Pourquoi me faut-il des données propres et une adresse de routage ?"):
        st.markdown(DONNEES_PROPRES)
    with st.expander("⚠️ Qu'est-ce que je risque ?"):
        st.markdown(SANCTIONS)
        st.caption("Amendes de la réforme : pas de sanction pour une première infraction (sur l'année en cours et les "
                   "3 précédentes) réparée spontanément ou dans les 30 jours suivant la demande de l'administration.")
    with st.expander("🛠️ Comment fonctionne cet outil ?"):
        st.markdown(FONCTIONNEMENT)
    with st.expander("🔒 Mes données sont-elles conservées ?"):
        st.markdown(CONSERVATION)
    st.markdown(":small[Sources officielles, consultées le 27/12/2026 : "
               "[calendrier](https://www.economie.gouv.fr/tout-savoir-sur-la-facturation-electronique-pour-les-entreprises) · "
               "[amendes de la réforme](https://entreprendre.service-public.gouv.fr/actualites/A18802) · "
               "[règles de facturation](https://entreprendre.service-public.gouv.fr/vosdroits/F23208) · "
               "[mentions obligatoires](https://entreprendre.service-public.gouv.fr/vosdroits/F31808) · "
               "[annuaire](https://www.economie.gouv.fr/entreprises/quest-ce-que-lannuaire-de-la-facturation-electronique)]")


# Les étapes facultatives, par thème : elles ne comptent pas dans les 4 étapes
FACULTATIF = [
    ("Mes process", [
        "Décider quels champs facultatifs rendre obligatoires chez moi (liste ci-dessous, à régler dans ⚙️ Paramètres)",
        "Définir le cycle de validation de mes factures : qui crée, qui vérifie, qui valide et qui corrige",
        "Décider qui suit les factures sur la plateforme, et qui réagit à un refus ou à un rejet",
    ]),
    ("Mes données", [
        "Supprimer les doublons et archiver les clients inactifs",
        "Identifier les clients qui ont plusieurs adresses de routage, afin de sélectionner la ou les bonnes adresses à utiliser",
        "Relire mon catalogue : désignations, unités et taux de TVA",
    ]),
    ("Mes clients et mon équipe", [
        "Demander à mes principaux clients les références qu'ils exigent (n° de commande, contrat, code service…)",
        "Former l'équipe aux nouvelles mentions et au vocabulaire de la réforme",
        "Faire un essai avec un client avant le 1er septembre 2027",
    ]),
]


def suis_je_pret():
    st.header("Suis-je prêt ? Les étapes à respecter", anchor=False)
    with st.container(border=True, key="bloc_pret"):
        st.write("Suivez les étapes dans l'ordre et cochez ce qui est déjà fait.")
        faites = sum(st.checkbox(f"**{i + 1} ·** {action}", key=f"action_{i}") for i, action in enumerate(ACTIONS))
        st.progress(faites / len(ACTIONS), text=f"{faites} étape(s) sur {len(ACTIONS)}")
    with st.container(border=True, key="bloc_facultatif"):
        st.subheader("Pour aller plus loin (facultatif)", anchor=False)
        st.write("Rien d'obligatoire ici, mais c'est le bon moment pour remettre les choses à plat. Ces points ne comptent pas dans les 4 étapes.")
        for theme, points in FACULTATIF:
            st.markdown(f"**{theme}**")
            for point in points:
                st.checkbox(point, key=f"facultatif_{point}")
        with st.expander(f"Voir les {len(METIER)} champs facultatifs à passer en revue"):
            st.write("Pour chacun, demandez-vous : un client peut-il refuser ma facture s'il manque ? Si oui, cochez-le dans ⚙️ Paramètres.")
            for groupe in dict.fromkeys(m["g"] for m in METIER):
                st.markdown(f"**{groupe} :** " + ", ".join(m["l"] for m in METIER if m["g"] == groupe))
            st.caption("Attention au n° de bon de commande : il devient obligatoire dès que votre client en a établi un.")
        st.caption("Les cases de cet onglet ne sont pas enregistrées.")


def verifier_clients():
    if "cle_clients" not in st.session_state:
        st.session_state.cle_clients, st.session_state.exemple_clients = 0, False

    def exemple():
        st.session_state.cle_clients += 1
        st.session_state.exemple_clients = True

    def depot():
        st.session_state.exemple_clients = False

    texte = None
    st.header("Vérifier mon référentiel client", anchor=False)
    with st.container(border=True, key="bloc_clients_depot"):
        st.subheader("Étape 1 · Déposez votre fichier clients", anchor=False)
        st.write("Un fichier CSV (dans Excel : « Enregistrer sous », format CSV), avec les colonnes "
                 "**nom, siren, tva, adresse, code postal, ville, pays**.")
        st.caption("Pour un client particulier, ajoutez une colonne « type » avec la valeur « particulier ».")
        st.markdown("🔒 **Démo en ligne :** utilisez l'exemple ou un fichier sans données confidentielles.")
        fichier = st.file_uploader("Fichier clients CSV", type="csv", key=f"csv{st.session_state.cle_clients}",
                                   on_change=depot, label_visibility="collapsed")
        g, d = st.columns(2)
        g.button("Pas de fichier ? Essayer avec un exemple", on_click=exemple)
        d.download_button("Télécharger un modèle", EXEMPLE_CLIENTS.encode("utf-8-sig"), "modele-clients.csv", "text/csv")
        if fichier:
            donnees = fichier.getvalue()
            try:
                texte = donnees.decode("utf-8-sig")
            except UnicodeDecodeError:
                texte = donnees.decode("cp1252", errors="replace")  # CSV enregistré par un Excel français
        elif st.session_state.exemple_clients:
            texte = EXEMPLE_CLIENTS
            st.info("Fichier d'exemple analysé. Les clients sont fictifs.")
    if texte is None:
        return
    try:
        res = analyse_clients(texte)
    except csv.Error:
        st.error("Impossible de lire ce fichier. Enregistrez-le au format CSV, puis déposez-le à nouveau.")
        return
    if not res["nom_trouve"] or not res["lignes"]:
        st.error("Aucun client lu. La première ligne doit contenir les titres des colonnes, dont « nom ».")
        return

    fautes = [l for l in res["lignes"] if l["erreurs"]]
    doutes = [l for l in res["lignes"] if l["alertes"] and not l["erreurs"]]
    with st.container(border=True, key="bloc_clients_compte"):
        st.subheader("Étape 2 · Lisez le résultat", anchor=False)
        if res["manquantes"]:
            st.warning("Colonnes absentes, donc non contrôlées : " + ", ".join(res["manquantes"]) + ".", icon="⚠️")
        cases = st.columns(3)
        cases[0].metric("✅ Sans problème", len(res["lignes"]) - len(fautes) - len(doutes))
        cases[1].metric("❌ À corriger", len(fautes))
        cases[2].metric("⚠️ À vérifier", len(doutes))
    with st.container(border=True, key="bloc_clients_liste"):
        st.subheader("Étape 3 · Corrigez votre fichier", anchor=False)
        if not fautes and not doutes:
            st.success("Rien à signaler sur les colonnes contrôlées.", icon="✅")
        else:
            st.write("Corrigez ces lignes dans votre logiciel ou votre fichier, puis déposez-le à nouveau.")
            st.table([{"Ligne": l["n"], "Client": l["nom"] or "(sans nom)",
                       "Problèmes": " · ".join(["❌ " + e for e in l["erreurs"]] + ["⚠️ " + a for a in l["alertes"]])}
                      for l in fautes + doutes])
            st.download_button("Télécharger les lignes à corriger (Excel)", csv_clients(res),
                               "clients-a-corriger.csv", "text/csv", type="primary")
        st.caption("L'outil ne modifie pas votre fichier et ne vérifie pas que l'entreprise existe. "
                   "Votre fichier n'est pas conservé.")


@st.dialog("Paramètres : les règles de votre entreprise", width="large")
def parametres(actives):
    st.write("Cochez les données que votre entreprise exige en plus de la loi, par exemple un numéro de commande, "
             "puis enregistrez. À faire une seule fois.")
    groupes = list(dict.fromkeys(m["g"] for m in METIER))
    choix = []
    for i, colonne in enumerate(st.columns(2)):
        for groupe in groupes[i::2]:
            colonne.markdown(f"**{groupe}**")
            choix += [m["id"] for m in METIER if m["g"] == groupe
                      and colonne.checkbox(f"{m['l']} :gray[· {m['code']}]", value=m["id"] in actives, key=f"regle_{m['id']}")]
    st.caption("Ces règles ne changent pas le score légal. Pour les retrouver la prochaine fois, "
               "gardez la page en favori après avoir enregistré.")
    if st.button("Enregistrer", type="primary"):
        if choix:
            st.query_params["regles"] = ",".join(choix)
        else:
            st.query_params.pop("regles", None)
        st.rerun()


# Les règles cochées sont gardées dans l'adresse de la page (…?regles=cmd,ctr) : chaque visiteur a les siennes
enregistrees = st.query_params.get("regles", "").split(",")
coches = [m["id"] for m in METIER if m["id"] in enregistrees]

titre, reglage = st.columns([4, 1], vertical_alignment="bottom")
titre.title("Contrôleur de factures")
if reglage.button("⚙️ Paramètres", width="stretch"):
    parametres(coches)
st.markdown("#### Préparez vos factures à la réforme, avant qu'elles soient refusées")
st.markdown("✅ Être prêt à temps · 📉 Éviter les refus · 👥 Former vos équipes · 🗂️ Nettoyer vos fichiers")
st.markdown("📤 Uniquement pour les factures que vous **émettez** (vos ventes).")
onglet_reforme, onglet_pret, onglet_verif, onglet_ref = st.tabs([
    "1 · La réforme", "2 · Suis-je prêt ?", "3 · Ma facture", "4 · Mes clients"])
with onglet_reforme:
    comprendre_la_reforme()
with onglet_pret:
    suis_je_pret()
with onglet_ref:
    verifier_clients()

# « cle » : la changer vide le champ de dépôt. « exemple » : la facture d'exemple est-elle affichée ?
if "cle" not in st.session_state:
    st.session_state.cle, st.session_state.exemple = 0, False


def choisir_exemple():
    st.session_state.cle += 1
    st.session_state.exemple = True


def choisir_pdf():
    st.session_state.exemple = False


with onglet_verif:
    st.header("Vérifier les données manquantes de ma facture", anchor=False)
    st.write("Déposez votre facture, lisez le résultat, puis copiez le message de correction. Pas de compte, rien à installer.")

    # --- Étape 1 : le dépôt ---
    res, texte, nom = None, None, "facture-exemple"
    with st.container(border=True, key="bloc_depot"):
        st.subheader("Étape 1 · Déposez votre facture", anchor=False)
        if coches:
            st.caption(f"Règles de votre entreprise actives : {len(coches)} (modifiables dans ⚙️ Paramètres).")
        st.write("Glissez votre fichier PDF dans le cadre, ou cliquez sur « Upload » pour le choisir.")
        st.markdown("🔒 **Démo en ligne :** utilisez l'exemple ou une facture sans données confidentielles.")
        fichier = st.file_uploader("Facture PDF", type="pdf", key=f"pdf{st.session_state.cle}", on_change=choisir_pdf,
                                   label_visibility="collapsed")
        st.button("Pas de facture ? Essayer avec un exemple", on_click=choisir_exemple, type="primary")
        if fichier:
            try:
                texte = lire_pdf(fichier)
                if texte is None:
                    st.error("Ce PDF ne contient pas de texte lisible (facture scannée ?). "
                             "Déposez un PDF généré par un logiciel de facturation.")
                else:
                    res, nom = analyse(texte), fichier.name.rsplit(".", 1)[0]
            except Exception:
                st.error("Impossible de lire ce fichier. Vérifiez qu'il s'agit bien d'un PDF, puis déposez-le à nouveau.")
        elif st.session_state.exemple:
            texte = SAMPLE
            res = analyse(texte)
            st.info("Facture d'exemple analysée. Elle est fictive et volontairement incomplète.")

    if res:
        res["regles"] = regles_of(texte, coches)
        refus = [r for r in res["regles"] if r["statut"] == "absente"]
        absentes = [r for r in res["mentions"] if r["statut"] == "absente"]
        douteuses = [r for r in res["mentions"] if r["statut"] == "douteuse"]

        # --- Étape 2 : le score et le verdict ---
        with st.container(border=True, key="bloc_resultat"):
            st.subheader("Étape 2 · Lisez le résultat", anchor=False)
            morceaux = []
            if absentes:
                morceaux.append(f"{len(absentes)} absente{'s' if len(absentes) > 1 else ''}")
            if douteuses:
                morceaux.append(f"{len(douteuses)} douteuse{'s' if len(douteuses) > 1 else ''}")
            # La couleur du score suit le verdict : rouge, orange ou vert
            couleur = ("light-dark(#c8371e,#ff6a4d)" if absentes else "light-dark(#9a6200,#f0b84a)" if douteuses or refus
                       else "light-dark(#1f6b3a,#6fd08f)")
            if absentes:
                st.error(f"**Votre facture est à corriger** : mentions {', '.join(morceaux)}.", icon="❌")
            elif douteuses or refus:
                n = len(douteuses) + len(refus)
                st.warning(f"**{n} point{'s' if n > 1 else ''} à vérifier avant l'envoi** : la liste est ci-dessous.", icon="⚠️")
            else:
                st.success("**Votre facture est conforme** : toutes les mentions attendues sont là.", icon="✅")
            cases = st.columns(3 if coches else 2)
            cases[0].markdown("Score de conformité", help="Une mention présente vaut 1 point, une mention douteuse ½ point, une mention absente 0.")
            cases[0].html(f'<div style="font-size:4rem;font-weight:800;line-height:1;color:{couleur}">{res["score"]} %</div>')
            cases[1].metric("Dépôt sur une plateforme", PLATEFORME_COURT[res["plateforme"]["statut"]],
                            help="La facture électronique passe par une plateforme agréée. Pendant la période de transition, elle "
                                 "lit les données essentielles (★) du PDF et refuse la facture s'il en manque une.")
            if coches:
                cases[2].metric("Règles de votre entreprise",
                                f"{'❌' if refus else '✅'} {len(coches) - len(refus)} sur {len(coches)}",
                                help="Ces règles ne changent pas le score, qui ne porte que sur les mentions légales.")
            st.html(f'<div style="height:12px;border-radius:6px;background:rgba(128,128,128,.3)">'
                    f'<div style="height:100%;border-radius:6px;width:{res["score"]}%;background:{couleur}"></div></div>')
            if res["plateforme"]["statut"] != "pret":
                st.write(verdict_plateforme(res["plateforme"]))  # la raison : les données ★ en cause

        # --- Étape 3 : les corrections, d'abord les absentes, puis les douteuses, puis les règles de l'entreprise ---
        with st.container(border=True, key="bloc_corrections"):
            st.subheader("Étape 3 · Choisissez les points à corriger", anchor=False)
            todo = absentes + douteuses + refus
            if todo:
                st.write("Tout est coché : décochez ce que vous ne voulez pas demander. Le message se met à jour.")
                choisis = []
                for titre_groupe, groupe in (("❌ À ajouter", absentes), ("⚠️ À vérifier", douteuses),
                                             ("🏢 Demandé par votre entreprise", refus)):
                    if not groupe:
                        continue
                    st.markdown(f"#### {titre_groupe} ({len(groupe)})")
                    for r in groupe:
                        if st.checkbox(f"**{r['mention']}**{' ★' if r.get('plateforme') else ''}  \n{r['conseil']}",
                                       value=True, key=f"corr_{st.session_state.cle}_{nom}_{titre_groupe}_{r['mention']}"):
                            choisis.append(r)
                st.caption("★ essentielle pour le dépôt sur une plateforme.")
                if choisis:
                    st.write("Copiez ce message avec l'icône en haut à droite du cadre, et envoyez-le à la personne "
                             "qui fait vos factures (ou gardez-le comme liste pour vous).")
                    st.code(message_correction(res["champs"], choisis), language=None, wrap_lines=True)
                else:
                    st.info("Cochez au moins un point pour préparer le message.")
            else:
                st.write("Rien à corriger : votre facture est prête à être envoyée.")

        # --- Pour aller plus loin : replié par défaut ---
        with st.expander("Voir les données lues sur la facture"):
            st.write("Comparez ces valeurs avec votre facture, pour vérifier que l'outil l'a bien lue.")
            lus = {l: res["champs"][k] for k, l in FLD.items() if res["champs"].get(k)}
            st.table({"Donnée": list(lus), "Valeur": list(lus.values())})

        with st.expander(f"Voir le détail des {len(MENTIONS)} mentions contrôlées"):
            st.caption("Code : référence de la donnée dans la norme européenne EN 16931. "
                       "« À vérifier » : mention obligatoire seulement dans certains cas, sans effet sur le score.")
            for groupe in (CLASSIQUES, REFORME, DONNEES, ENTREPRISE):
                rows = res["regles"] if groupe == ENTREPRISE else [r for r in res["mentions"] if r["groupe"] == groupe]
                if not rows:
                    continue
                st.markdown(f"**{groupe}**")
                lignes = [{"Mention": r["mention"] + (" ★" if r.get("plateforme") else ""), "Statut": LBL[r["statut"]],
                           "Trouvé ou à corriger": r["extrait"] if r["statut"] == "presente" else r["conseil"], "Code": r["code"]}
                          for r in rows]
                # Hauteur calculée pour afficher toutes les lignes sans barre de défilement
                st.dataframe(lignes, hide_index=True, width="stretch", height=35 * (len(lignes) + 1) + 3)

        with st.expander("Télécharger le résultat"):
            st.write("Choisissez le CSV pour l'ouvrir dans Excel, ou le JSON pour le transmettre à un autre logiciel.")
            b1, b2, _ = st.columns([1, 1, 2])
            b1.download_button("CSV (Excel)", to_csv(res), f"{nom}-controle.csv", "text/csv", width="stretch")
            b2.download_button("JSON", json.dumps(res, ensure_ascii=False, indent=2).encode("utf-8"),
                               f"{nom}-controle.json", "application/json", width="stretch")

st.caption("Démo pédagogique, qui ne remplace pas l'avis d'un expert-comptable. Votre fichier n'est pas conservé.")
with st.expander("Sources réglementaires"):
    st.markdown("- [Service-Public, mentions obligatoires sur une facture](https://entreprendre.service-public.gouv.fr/vosdroits/F31808)\n"
                "- [impots.gouv.fr, données de facture](https://www.impots.gouv.fr/facturation-electronique-donnees-de-facture)\n"
                "- [FNFE-MPE, fiche « Les données requises » (février 2024)](https://fnfe-mpe.org)\n"
                "- Code général des impôts, annexe II, art. 242 nonies A ; Code de commerce, art. L441-9")
