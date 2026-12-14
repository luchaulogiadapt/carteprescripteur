#!/usr/bin/env python3
"""
build.py : construit les données de la carte des prescripteurs.

Entrées
  data/hubspot_export.csv   export CSV des contacts HubSpot (filtre « Catégorie de prescripteur » est connue).
                            Colonnes reconnues par mots-clés : Record ID, Prénom, Nom, Type de prescripteur,
                            Catégorie de prescripteur, Département d'intervention, Adresse, Code postal, Ville,
                            Phase du contact prescripteur, Last Contacted (ou Dernier contact).
  data/suivi/*.json         un fichier par échange (créé par l'artefact « Compte rendu prescripteur »).
  scripts/ref/communes.json référentiel des communes (code INSEE → nom, département, intercommunalité, centre, codes postaux).

Sorties
  data/prescripteurs.json   un objet par contact, avec sa zone d'intervention.
  data/suivi.json           le dernier échange de chaque contact, et le nombre d'échanges.

Règle de zone (même règle que zones_prescripteurs.py, validée le 19/11/2026)
  - Quatre catégories : CLIC, ECFR, EPCI, Département (Conseil départemental, MDS, MDPH). Les autres types sont ignorés.
  - CLIC, ECFR, EPCI : l'intercommunalité de l'adresse (EPT en petite couronne).
  - Un CLIC ou un ECFR seul de sa catégorie dans son département couvre tout le département.
  - Département : tout le département.
  - Une fiche de suivi peut imposer la zone (champ "zone" : liste d'identifiants de zones ou "D14").

Lancement :  python3 scripts/build.py
"""
import csv, glob, json, os, re, sys, unicodedata, hashlib
from collections import Counter, defaultdict
from datetime import datetime

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(RACINE, *a)

# Les quatre catégories de la carte, par valeur du « Type de prescripteur » HubSpot.
# Zone : intercommunalité de l'adresse pour CLIC, ECFR et EPCI ; département entier pour le Département.
FAMILLES = {
    "CLIC - Centre Local d'Information et de Coordination": "CLIC",
    "Espace Conseil France Rénov'": "ECFR",
    "EPCI - Établissement Public de Coopération Intercommunale": "EPCI",
    "Conseil départemental": "Département",
    "CFPPA - Conférence des Financeurs de la Prévention de la Perte d'Autonomie": "Département",  # MDS
    "MDPH - Maison Départementale des Personnes Handicapées": "Département",
}

def sans_accent(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn').lower()

def cle(s):
    s = sans_accent(s).replace('œ', 'oe')
    s = re.sub(r'\bst\b', 'saint', s); s = re.sub(r'\bste\b', 'sainte', s)
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\bcedex\b.*', '', s))

def colonne(entetes, *mots, obligatoire=True):
    for h in entetes:
        if all(sans_accent(m) in sans_accent(h) for m in mots):
            return h
    if obligatoire:
        sys.exit(f"Colonne introuvable ({' + '.join(mots)}). En-têtes trouvés : {entetes}")
    return None

def date_iso(v):
    v = (v or '').strip()
    if not v:
        return ''
    if re.fullmatch(r'\d{12,13}', v):  # horodatage en millisecondes
        return datetime.utcfromtimestamp(int(v) / 1000).strftime('%Y-%m-%d')
    for f in ('%Y-%m-%d %H:%M', '%Y-%m-%d', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%m/%d/%Y'):
        try:
            return datetime.strptime(v[:len(datetime.now().strftime(f))], f).strftime('%Y-%m-%d')
        except ValueError:
            pass
    m = re.match(r'(\d{4}-\d{2}-\d{2})', v)
    return m.group(1) if m else ''

def lire_csv(chemin):
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            with open(chemin, encoding=enc, newline='') as f:
                txt = f.read()
            break
        except UnicodeDecodeError:
            continue
    sep = ';' if txt.split('\n', 1)[0].count(';') > txt.split('\n', 1)[0].count(',') else ','
    return list(csv.DictReader(txt.splitlines(), delimiter=sep))

class Communes:
    def __init__(self):
        ref = json.load(open(P('scripts', 'ref', 'communes.json'), encoding='utf-8'))
        self.c = ref['communes']        # insee → [nom, dep, zone, lat, lon, [cp]]
        self.noms_zones = ref['zones']
        self.par_cp, self.par_dep = defaultdict(list), defaultdict(list)
        for code, x in self.c.items():
            for cp in x[5]:
                self.par_cp[cp].append(code)
            self.par_dep[x[1]].append(code)

    def trouver(self, cp, ville, dep=''):
        cp = re.sub(r'\D', '', cp or '')[:5]
        cp = cp.zfill(5) if cp else ''
        cands = self.par_cp.get(cp, [])
        if len(cands) == 1:
            return cands[0]
        k = cle(ville)
        if k:
            for pool in (cands, self.par_dep.get(dep or cp[:2], [])):
                m = [x for x in pool if cle(self.c[x][0]) == k]
                if m:
                    return m[0]
            m = [x for x in cands if k in cle(self.c[x][0]) or cle(self.c[x][0]) in k]
            if len(m) == 1:
                return m[0]
        for pref, code in (('75', '75056'), ('690', '69123'), ('130', '13055')):
            if cp.startswith(pref) and code in self.c:
                return code
        return cands[0] if cands else None

def famille(type_):
    t = sans_accent(type_)
    for k, v in FAMILLES.items():
        if sans_accent(k) == t or sans_accent(k)[:20] == t[:20]:
            return v
    return ''

def decaler(lat, lon, ident):
    """Petit décalage stable pour que les structures d'une même commune ne se superposent pas."""
    h = hashlib.md5(ident.encode()).digest()
    return round(lat + (h[0] - 128) / 128 * 0.006, 5), round(lon + (h[1] - 128) / 128 * 0.009, 5)

def charger_suivi():
    par_id = defaultdict(list)
    for f in glob.glob(P('data', 'suivi', '*.json')):
        try:
            d = json.load(open(f, encoding='utf-8'))
        except Exception as e:
            print(f"⚠️  Fichier de suivi illisible, ignoré : {os.path.basename(f)} ({e})")
            continue
        hid = re.sub(r'\D', '', str(d.get('hubspot_id', '')))
        if not hid:
            print(f"⚠️  Fichier sans hubspot_id, ignoré : {os.path.basename(f)}")
            continue
        d['hubspot_id'] = hid
        par_id[hid].append(d)
    suivi = {}
    for hid, lst in par_id.items():
        lst.sort(key=lambda d: d.get('date', ''))
        dernier = dict(lst[-1])
        # un champ vide dans le dernier échange reprend la valeur connue la plus récente
        for champ in ('connait', 'oriente_vers', 'support', 'depliants', 'zone', 'structure', 'commune', 'categorie'):
            if not dernier.get(champ):
                for d in reversed(lst[:-1]):
                    if d.get(champ):
                        dernier[champ] = d[champ]
                        break
        dernier['nb_echanges'] = len(lst)
        dernier['historique'] = [{'date': d.get('date', ''), 'resume': d.get('resume', '')} for d in lst[:-1]][-5:]
        suivi[hid] = dernier
    return suivi

def main():
    com = Communes()
    chemin = P('data', 'hubspot_export.csv')
    if not os.path.exists(chemin):
        print("⚠️  data/hubspot_export.csv introuvable : la carte est publiée sans prescripteurs.")
        json.dump({'genere_le': datetime.now().strftime('%Y-%m-%d %H:%M'), 'contacts': []},
                  open(P('data', 'prescripteurs.json'), 'w', encoding='utf-8'))
        json.dump(charger_suivi(), open(P('data', 'suivi.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        return
    rows = lire_csv(chemin)
    H = list(rows[0].keys())
    C = dict(id=colonne(H, 'Record ID') if colonne(H, 'Record ID', obligatoire=False) else colonne(H, 'ID de fiche'),
             prenom=colonne(H, 'Prénom', obligatoire=False) or colonne(H, 'First Name', obligatoire=False),
             nom=colonne(H, 'Nom', obligatoire=False) or colonne(H, 'Last Name', obligatoire=False),
             type=colonne(H, 'Type de prescripteur'),
             cat=colonne(H, 'Catégorie de prescripteur', obligatoire=False),
             dep=colonne(H, "Département d'intervention", obligatoire=False),
             adr=colonne(H, 'Adresse', obligatoire=False) or colonne(H, 'Street Address', obligatoire=False),
             cp=colonne(H, 'Code postal', obligatoire=False) or colonne(H, 'Postal Code', obligatoire=False),
             ville=colonne(H, 'Ville', obligatoire=False) or colonne(H, 'City', obligatoire=False),
             phase=colonne(H, 'Phase du contact', obligatoire=False),
             last=colonne(H, 'Last Contacted', obligatoire=False) or colonne(H, 'Dernier contact', obligatoire=False))
    if C['nom'] and C['prenom'] == C['nom']:
        C['prenom'] = None
    suivi = charger_suivi()

    contacts, sans_lieu, hors, vus = [], Counter(), 0, set()
    for r in rows:
        hid = re.sub(r'\D', '', r.get(C['id'], ''))
        if not hid:
            continue
        vus.add(hid)
        type_ = (r.get(C['type']) or '').strip()
        fam = famille(type_) or (suivi.get(hid, {}).get('categorie') or '')
        if fam not in ('CLIC', 'ECFR', 'EPCI', 'Département'):
            hors += 1
            continue
        deps = [d.strip().zfill(2) for d in re.split(r'[;,]', r.get(C['dep'], '') if C['dep'] else '') if d.strip()]
        code = com.trouver(r.get(C['cp'], '') if C['cp'] else '', r.get(C['ville'], '') if C['ville'] else '',
                           deps[0] if deps else '')
        nom = ' '.join(x for x in ((r.get(C['prenom']) or '').strip() if C['prenom'] else '',
                                   (r.get(C['nom']) or '').strip() if C['nom'] else '') if x)
        if not code and suivi.get(hid, {}).get('commune') in com.c:
            code = suivi[hid]['commune']
        if not code:
            sans_lieu[type_ or '(sans type)'] += 1
            continue
        x = com.c[code]
        lat, lon = decaler(x[3], x[4], hid) if x[3] else (None, None)
        if lat is None:
            sans_lieu[type_ or '(sans type)'] += 1
            continue
        phase = (r.get(C['phase']) or '').strip() if C['phase'] else ''
        contacts.append(dict(
            i=hid, n=nom or (suivi.get(hid, {}).get('structure') or '(sans nom)'), t=type_ or 'Non renseigné',
            c=(r.get(C['cat']) or '').strip() if C['cat'] else '',
            d=deps[0] if deps else x[1],
            a=' '.join(v for v in ((r.get(C['adr']) or '').strip() if C['adr'] else '',
                                   (r.get(C['cp']) or '').strip() if C['cp'] else '',
                                   (r.get(C['ville']) or '').strip() if C['ville'] else '') if v),
            v=x[0], p=phase, lc=date_iso(r.get(C['last'], '')) if C['last'] else '',
            g=fam, u=x[2] if not code.startswith('75') else '', la=lat, lo=lon))

    # contacts absents de l'export mais décrits dans un fichier de suivi (champs "categorie" et "commune")
    for hid, sv in suivi.items():
        if hid in vus or sv.get('categorie') not in ('CLIC', 'ECFR', 'EPCI', 'Département') or sv.get('commune') not in com.c:
            continue
        x = com.c[sv['commune']]
        lat, lon = decaler(x[3], x[4], hid)
        contacts.append(dict(i=hid, n=sv.get('structure') or hid, t=sv['categorie'], c='', d=x[1], a='', v=x[0], p='Réactivé',
                             lc=sv.get('date', ''), g=sv['categorie'], u=x[2] if not sv['commune'].startswith('75') else '', la=lat, lo=lon))

    # structure seule de son type dans son département → tout le département
    n_fam_dep = Counter((c['g'], c['d']) for c in contacts)
    for c in contacts:
        if c['g'] == 'Département':
            c['z'] = ['D' + c['d']]
        elif c['g'] == 'EPCI':
            c['z'] = [c['u']] if c['u'] else []
        else:  # CLIC, ECFR : seule structure de sa catégorie dans le département → tout le département
            c['z'] = ['D' + c['d']] if n_fam_dep[(c['g'], c['d'])] == 1 else ([c['u']] if c['u'] else [])
        s = suivi.get(c['i'])
        if s and s.get('zone'):
            z = s['zone']
            c['z'] = [z] if isinstance(z, str) else list(z)
        del c['u']

    os.makedirs(P('data'), exist_ok=True)
    json.dump({'genere_le': datetime.now().strftime('%Y-%m-%d %H:%M'), 'contacts': contacts},
              open(P('data', 'prescripteurs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(suivi, open(P('data', 'suivi.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

    ids = {c['i'] for c in contacts}
    orphelins = [k for k in suivi if k not in ids]
    print(f"Contacts placés : {len(contacts)} · hors des 4 catégories (ignorés) : {hors} · fiches de suivi : {len(suivi)}")
    if sans_lieu:
        print(f"Contacts sans commune reconnue (non placés) : {sum(sans_lieu.values())} → {dict(sans_lieu.most_common(8))}")
    if orphelins:
        print(f"Fiches de suivi non affichées (contact hors des 4 catégories ou sans commune) : {', '.join(orphelins)}")

if __name__ == '__main__':
    main()
