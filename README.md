# Carte des prescripteurs – Logiadapt'

Carte des prescripteurs institutionnels suivis dans HubSpot, en quatre catégories : **CLIC**, **ECFR**, **EPCI** et **Département** (Conseil départemental, MDS, MDPH), avec leur zone d'intervention. La zone devient verte quand on a échangé avec le prescripteur pendant le trimestre en cours.

- **Filtres** : par catégorie (une ou plusieurs à la fois), par département, par statut (échangé ce trimestre, contacté sans échange, pas contacté) et par recherche.
- **Fiche d'un prescripteur** (au clic) : lien HubSpot, adresse, zone, date du dernier échange, dernière activité HubSpot, phase, dépliants, opérateurs qu'il connaît, vers qui il oriente, avec quel support, résumé. Un champ inconnu reste vide.
- **Clic sur une zone** : liste des prescripteurs qui la couvrent.
- **Bouton « Comparer les comptes rendus »** : tous les comptes rendus des prescripteurs affichés dans un même tableau, triable par colonne.

> ⚠️ **Confidentialité.** Le dépôt contient des noms de contacts et ce que les prescripteurs nous ont dit. Le dépôt doit être **privé**. Une page GitHub Pages est publique, même depuis un dépôt privé, sauf avec GitHub Enterprise Cloud (option « Private » dans *Settings → Pages*). Sans GitHub Enterprise, n'activez pas Pages : utilisez la version de la carte publiée en artefact Claude, visible seulement dans Logiadapt'.

## Ce que contient le dépôt

| Fichier | Rôle |
|---|---|
| `index.html` | La carte (Leaflet). |
| `data/hubspot_export.csv` | Export HubSpot des contacts des quatre catégories (1 404 contacts au 14/12/2026). **À remplacer à chaque mise à jour complète.** |
| `data/suivi/*.json` | Un fichier par échange avec un prescripteur. Créé par l'artefact « Compte rendu prescripteur ». |
| `data/geo/` | Contours des intercommunalités (EPT en petite couronne) et des départements, simplifiés. |
| `scripts/build.py` | Construit `data/prescripteurs.json` et `data/suivi.json` à partir des deux sources ci-dessus. |
| `scripts/ref/communes.json` | Référentiel des communes (code postal, ville → intercommunalité, centre). |
| `.github/workflows/carte.yml` | À chaque modification, reconstruit la carte et la publie sur GitHub Pages. |

## Mise en place (une seule fois)

1. Sur GitHub : **New repository**, nom `carte-prescripteurs`, visibilité **Private**.
2. **Add file → Upload files** : glissez tout le contenu du dossier (y compris le dossier caché `.github`), puis **Commit changes**.
3. **Settings → Pages** : dans *Source*, choisissez **GitHub Actions**. Avec GitHub Enterprise, choisissez aussi la visibilité **Private**.
4. **Actions** : le travail « Construire et publier la carte » se lance seul. Au bout de 1 à 2 minutes, l'adresse de la carte s'affiche dans *Settings → Pages*.
5. Dans l'artefact « Compte rendu prescripteur », renseignez le dépôt (`votre-compte/carte-prescripteurs`) une fois : il est retenu.

## Après chaque échange avec un prescripteur

1. Ouvrez l'artefact **Compte rendu prescripteur**.
2. Collez le lien de la fiche HubSpot, choisissez la date, le format et les dépliants, puis tapez ou dictez vos notes.
3. **Préparer le compte rendu avec Claude** : Claude remplit le résumé, la catégorie, le type, le département, les opérateurs connus, vers qui ils orientent et avec quel support. Corrigez si besoin.
4. **Mettre à jour la fiche HubSpot** : le tableau montre avant/après. La phase passe en « (Ré)activé ». Les notes déjà présentes sont gardées sous le nouveau résumé.
5. **Ouvrir GitHub** : le fichier `data/suivi/<id>_<date>.json` est déjà nommé et rempli. Cliquez sur **Commit changes** deux fois. La carte se met à jour en 1 à 2 minutes.

Pour corriger un échange : ouvrez son fichier dans `data/suivi`, cliquez sur le crayon, modifiez, **Commit changes**.

## Mise à jour complète depuis HubSpot (une fois par mois, par exemple)

1. HubSpot → Contacts → filtre **« Type de prescripteur »** est l'un de : CLIC, ECFR, EPCI, Conseil départemental, MDS – Maison de la Solidarité, MDPH.
2. **Exporter** → format CSV, avec ces colonnes : Record ID, Prénom, Nom, Type de prescripteur, Département d'intervention, Adresse, Code postal, Ville, Phase du contact prescripteur, Last Contacted.
3. Renommez le fichier `hubspot_export.csv`.
4. GitHub → dossier `data` → **Add file → Upload files** → déposez le fichier (il remplace l'ancien) → **Commit changes**.

## Règles de la carte

- **Échangé ce trimestre (vert)** : un compte rendu daté de ce trimestre, ou la phase « (Ré)activé » avec une activité HubSpot ce trimestre. Le trimestre se recalcule tout seul (le 1er janvier, avril, juillet et octobre, tout redevient « à appeler »).
- **Contacté, sans échange (orange)** : une activité HubSpot ce trimestre (mail de campagne par exemple), ou la phase « Tentative de contact en cours ».
- **Zone d'intervention** (même règle que `zones_prescripteurs.py`, validée le 19/11/2026) :
  - CLIC, ECFR, EPCI : l'intercommunalité de l'adresse (EPT en petite couronne) ;
  - un CLIC ou un ECFR seul de sa catégorie dans son département : tout le département ;
  - Département : tout le département.
  - Les autres types HubSpot (CCAS, France Services, libéraux…) ne sont pas sur la carte.
  - Un compte rendu peut imposer une autre zone avec le champ `"zone"` : `["D14"]` pour tout le Calvados, ou une liste d'identifiants d'intercommunalités (numéro SIREN, visible dans `data/geo/zones.geojson`).

## Format d'un fichier de suivi

```json
{
  "hubspot_id": "942889104631",
  "structure": "CLIC Pays d'Auge – antenne de Lisieux (14)",
  "date": "2026-12-11",
  "mode": "Teams",
  "depliants": "Promis",
  "connait": "Soliha ; CDHAT dans l'ouest du Calvados",
  "oriente_vers": "Soliha, jamais l'ECFR",
  "support": "",
  "resume": "N'avaient jamais entendu parler d'un autre opérateur. Frein : l'avance de 890 / 990 €."
}
```

Un champ vide reprend la dernière valeur connue d'un échange précédent.

Deux champs facultatifs servent quand la fiche HubSpot n'a ni code postal ni ville, ou n'est pas typée : `"commune"` (code INSEE, par exemple `"14366"` pour Lisieux) et `"categorie"` (`"CLIC"`, `"ECFR"`, `"EPCI"` ou `"Département"`).

## Tester sur un ordinateur

```
python3 scripts/build.py
python3 -m http.server 8000
```
puis ouvrir http://localhost:8000.

Sources des contours : découpage administratif Etalab (2026), contours des communes simplifiés.
