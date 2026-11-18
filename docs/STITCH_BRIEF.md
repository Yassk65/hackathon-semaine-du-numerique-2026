# Brief Stitch : maquettes du frontend

Ce fichier contient les prompts à coller dans **Google Stitch** pour générer les écrans :
- la **PWA terrain** (mobile) ;
- le **tableau de bord mairie** (desktop).

**Mode d'emploi :**
1. Créer **deux projets Stitch** : un « Mobile » pour la PWA, un « Web » pour le tableau de bord.
2. Coller d'abord le **prompt de contexte (§0)**, puis **un écran par prompt**, dans l'ordre. Stitch donne de meilleurs résultats écran par écran qu'avec un prompt géant.
3. Ensuite, itérer par petites retouches, par exemple « make the volume pictograms bigger » ou « use the orange from the palette for "À vérifier" ».
4. Exporter en HTML/Tailwind (ou vers Figma), puis réimplémenter en React. Le code exporté sert de **référence visuelle** : on ne le colle pas tel quel.

> ⚠️ **Les libellés, statuts et codes ci-dessous viennent du contrat**
> ([CONTRAT_PWA_API.md](CONTRAT_PWA_API.md)). Si Stitch invente d'autres états ou d'autres champs, les corriger : l'API ne connaît que ceux-là.

Les prompts sont en anglais, parce que Stitch les comprend mieux. **Tous les textes de l'interface sont imposés en français.**

---

## 0. Prompt de contexte (à coller en premier dans les deux projets)

```
Context: "Assainissement de Ouaga" is an open-source decision-support tool for waste management in
Ouagadougou, Burkina Faso. Field agents report illegal dumpsites with a mobile app that works OFFLINE;
the city's "Laabal" brigade verifies each report; the city hall plans collection points and truck routes
and compares scenarios (truck breakdowns, rainy season, new neighbourhood).

Design principles:
- ALL UI TEXT IN FRENCH (exact labels are given in each prompt).
- Sober, institutional, trustworthy public-service look. Not playful, no stock-photo illustrations.
- Every data item shows its ORIGIN with a small tag: "Synthétique" (violet), "Estimée" (blue), "Terrain" (green).
- Every provisional parameter shows a small amber badge "Provisoire".
- Status colors (use consistently everywhere):
  À vérifier = amber #D97706, Confirmé = green #15803D, Rejeté = red #B91C1C,
  Fusionné = grey #6B7280, Reçu = blue #2563EB.
- Primary color: deep green #14532D. Background #F9FAFB, surfaces white, text #111827.
- Font: Inter or system sans-serif. Generous touch targets, high contrast (WCAG AA), works in bright sunlight.
```

---

## 1. PWA terrain (projet Stitch « Mobile »)

Les contraintes communes à rappeler si Stitch dérive :
- Android d'entrée de gamme, utilisé en plein soleil et parfois avec des gants.
- Des **pictogrammes plutôt que du texte**, des boutons d'au moins 56 px.
- Navigation par une barre en bas, avec 3 onglets : **Signaler**, **Mes signalements**, **Réglages**.

### 1.1 Mes signalements (écran d'accueil)

```
Mobile screen "Mes signalements" (home). Top app bar: title "Mes signalements", on the right a
connectivity chip that can be "Hors ligne" (grey, cloud-off icon) or "En ligne" (green).
Below the bar, a sync banner: "3 en attente d'envoi" with a small "Envoyer maintenant" text button.
List of report cards, each with: a small thumbnail of the (already blurred) photo or a placeholder icon
if no photo, waste type with icon (e.g. "Ménager"), volume pictogram + label (e.g. "Brouette"),
relative time ("il y a 2 h"), and TWO status lines:
 - local sync state chip: "En attente" (grey), "Envoi…" (blue spinner), "Envoyé" (green check),
   "Erreur – nouvel essai à 10:42" (orange), "À corriger" (red);
 - server status chip once sent: "À vérifier", "Confirmé", "Rejeté : Hors de la commune", "Fusionné".
Large floating action button bottom-right: camera icon + "Signaler".
Bottom navigation: "Signaler", "Mes signalements" (active), "Réglages".
Show 5 example cards covering the different states.
```

### 1.2 Prise de photo

```
Mobile full-screen camera capture screen. Live camera viewfinder (show a street scene with a pile of
garbage). Big round shutter button at the bottom centre, "Sans photo" text button on the left,
close (X) top-left. Small hint at the top: "Cadrez le tas de déchets. Les visages et plaques seront
masqués automatiquement." No other clutter.
```

### 1.3 Aperçu et masquage (vie privée)

```
Mobile screen "Vérifier la photo". The captured photo fills the top 65% with 3 PIXELATED rectangles
(2 faces, 1 licence plate) each outlined in green with a tiny label "Visage" / "Plaque".
Below: summary line "2 visages et 1 plaque masqués automatiquement".
Tool row with two buttons: "Masquer une zone" (draw rectangle with finger, pencil-square icon) and
"Annuler la dernière zone". Info note with shield icon: "La photo d'origine n'est jamais enregistrée
ni envoyée." Bottom: secondary button "Reprendre", primary button "Valider la photo".
Also design the ERROR variant as a second artboard: grey placeholder instead of photo and message
"Masquage impossible : le signalement sera envoyé sans photo." with primary button "Continuer sans photo".
```

### 1.4 Formulaire du signalement

```
Mobile screen "Nouveau signalement", single scrollable page, no typing required except the optional comment.
1) Position card: small static map thumbnail with a pin, text "Précision : ± 8 m" with a green dot.
   Variant state: amber dot "Précision faible (± 120 m) – patientez ou rapprochez-vous d'un espace dégagé".
2) "Type de dépôt" – 6 large icon tiles in a 3x2 grid, single choice:
   "Ménager", "Plastiques", "Gravats", "Végétaux", "Mixte", "Autre".
3) "Volume estimé" – 4 large pictogram tiles in a row, single choice, with size hint under each:
   "Sac" (~0,05 m³), "Brouette" (~0,3 m³), "Charrette" (~1 m³), "Camion" (~6 m³).
4) Photo thumbnail row with "Modifier".
5) "Commentaire (facultatif)" multiline field, 500 characters max.
Sticky bottom primary button "Enregistrer" (full width). Under it, small text:
"Enregistré sur le téléphone, envoyé dès qu'il y a du réseau."
```

### 1.5 Confirmation

```
Mobile confirmation screen after saving offline. Large green check icon, title "Signalement enregistré",
subtitle "Il sera envoyé automatiquement dès le retour du réseau." Small card showing the report
summary (type, volume, time) with chip "En attente". Two buttons: primary "Nouveau signalement",
secondary "Voir mes signalements".
```

### 1.6 Détail d'un signalement

```
Mobile screen "Détail du signalement". Blurred photo at top (or placeholder). Key facts list:
type, volume, date/time, position with precision, team. Status timeline (vertical stepper):
"Enregistré sur le téléphone 09:30" → "Envoyé 09:31" → "À vérifier par Laabal" → "Confirmé 14:05 –
Laabal 2". Variant artboard for a rejected report: red card "Rejeté – Hors de la commune" with
explanation text. Variant for a flagged report: amber card "À vérifier – Position imprécise".
Note at bottom: "Un signalement envoyé ne peut plus être modifié. Pour corriger, créez-en un nouveau."
```

### 1.7 Réglages

```
Mobile screen "Réglages". Field "Nom de l'équipe" (text). Read-only row "Identifiant de l'appareil"
(anonymous, shortened UUID, info icon "Anonyme, ne contient aucune donnée personnelle").
Row "Données hors ligne" with storage used and "Carte de Ouagadougou téléchargée" (green check).
Row "Modèles de masquage" with status "Prêts hors ligne". Button "Forcer la synchronisation".
App version at the bottom.
```

---

## 2. Tableau de bord mairie (projet Stitch « Web », desktop 1440 px)

Gabarit commun :
- un bandeau vert foncé en haut, avec le titre « Assainissement de Ouaga », un sélecteur de **scénario** et une pastille d'état de l'API ;
- une navigation à gauche, avec ces entrées : **Carte**, **File Laabal**, **Scénarios**, **Comparaison**, **Plan d'arrondissement**, **Journal**.

### 2.1 Carte opérationnelle

```
Desktop web app, 1440px. Layout: top bar (deep green) with title "Assainissement de Ouaga", scenario
dropdown "Scénario : Référence", chip "API connectée". Left nav rail with: "Carte" (active), "File Laabal",
"Scénarios", "Comparaison", "Plan d'arrondissement", "Journal".
Main area: full-height map of a city (Ouagadougou) with:
 - dashed arrondissement boundaries with labels (e.g. "Baskuy");
 - report dots coloured by status (amber À vérifier, green Confirmé, red Rejeté, grey Fusionné),
   synthetic ones with a violet outline;
 - collection points as dark green squares with a translucent coverage radius;
 - truck routes as coloured polylines (one colour per truck), closed roads as red dashed lines with
   a "no entry" icon; unserved sites as hollow red circles.
Floating left panel over the map, 360px: "Couches" toggles with the legend above; a KPI block
"Collecté 1 240 t/j · Couverture 78 % · Non servi 96 t/j · Budget 92 %"; a button
"Importer un GeoJSON". Map popup example on one report: status, origin tag "Terrain", type, volume,
reasons list ("DOUBLON_PROBABLE – À 12 m du signalement …").
Bottom-right event toolbar: "Panne de camion", "Saison des pluies", "Fermer un tronçon",
"Dessiner un quartier", and a primary button "Recalculer le plan".
```

### 2.2 File Laabal (modération)

```
Desktop screen "File Laabal". Left: sortable table of reports to verify, columns: priority score bar,
photo thumbnail, type, volume, received time, origin tag, reasons as small chips
("Position imprécise", "Doublon probable", "Vitesse impossible", "Photo déjà utilisée").
Right: detail panel of the selected report: blurred photo, mini-map with nearby reports within 30 m,
decision history list (empty for now). Decision area with 3 buttons: green "Confirmer",
grey "Fusionner avec…" (opens a picker of nearby reports), red "Rejeter". A REQUIRED "Motif" text field
and "Équipe" field. Note: "Seuls les signalements confirmés entrent dans le plan de collecte."
Top filter chips: "À vérifier (427)", "Suspects", "Avec photo", "Origine : Terrain / Synthétique".
```

### 2.3 Scénarios et paramètres

```
Desktop screen "Scénarios". Left column: list of scenarios as cards: "Référence", "Panne de camions (-30 %)",
"Saison des pluies", "Nouveau quartier", "Budget réduit (-25 %)", "Hausse des abonnements",
"Crise combinée (répétition jury)" with an "hérite de : panne_camions, saison_pluies, nouveau_quartier" caption.
Main: parameter editor grouped in collapsible sections ("Flotte", "Pré-collecte", "Points de regroupement",
"Budget", "Réseau", "Simulation", "IA"). Each parameter row: label, editable value, unit in grey,
badge "Provisoire" (amber) or "Confirmé" (green), info icon with source tooltip.
Example rows: "Camions disponibles 21 / 30", "Production 0,6 kg/hab/jour", "Budget mensuel 450 000 000 FCFA",
"Saison : Pluies". Right side: "Recalculer" primary button and a progress card
"Recalcul en cours… arrondissement 7/12 – 14 s".
```

### 2.4 Comparaison avant / après

```
Desktop screen "Comparaison". Two synchronized maps side by side: "Avant : Référence" and
"Après : Crise combinée", with changed collection points highlighted (added = green plus, removed = red minus,
moved = arrow). Below: KPI comparison cards with deltas (green when better, red when worse):
"Tonnage collecté 1 240 → 1 010 t/j (-18 %)", "Couverture 78 % → 69 %", "Km parcourus", "Coût / tonne",
"Points déplacés 4 / 150". A table "Par quartier" with before/after/delta columns.
A "Contrôles de cohérence" panel with green checks: "Capacités respectées", "Aucun camion en panne affecté",
"Aucun tronçon fermé utilisé", "Budget respecté", "Temps de calcul 18 s".
A "Non servis" list with concrete reasons ("Isolé par voie non revêtue inondée", "Capacité insuffisante").
```

### 2.5 Diagnostic de crise (panneau IA)

```
Desktop side panel (480px) titled "Diagnostic". Top: alert card with the computed root cause, e.g.
"-9 camions = -72 t/jour ; 4 points isolés par des voies non revêtues inondées ; 6 points saturés".
Then "Stratégies de repli" chart: a Pareto front scatter plot (x = coût, y = tonnage collecté,
point size = risque sanitaire) with one recommended point highlighted. Below, 3 strategy cards with
toggles: "Renfort Laabal sur points saturés", "Fréquence réduite en zones peu denses",
"Reroutage préventif (risque d'enlisement)". Primary button "Appliquer le compromis recommandé".
Footer note: "Recommandation estimée – la décision reste humaine." with tag "Estimée".
```

### 2.6 Plan d'arrondissement (vue imprimable)

```
Printable A4 portrait page "Plan de collecte – Arrondissement de Baskuy", generated date, scenario name,
tag "Paramètres provisoires – à confirmer avec la mairie". Sections: overview map with points and routes,
table of collection points (name, capacity m³, emptying frequency), "Tournées par jour" table
(truck, departure, stops, km, load t), cost summary, "Secteurs prioritaires" list.
Clean black-and-white friendly layout, page numbers, footer "Données © contributeurs OpenStreetMap (ODbL)".
```

---

## 3. Après Stitch : ce qu'il faut garder du contrat

- **États locaux de la PWA :** `en_attente`, `envoi_en_cours`, `envoye`, `erreur`, `a_corriger`. Pas d'autres.
- **Statuts serveur :** `a_verifier`, `confirme`, `fusionne`, `rejete` (et `recu`).
- **Types :** `menager`, `plastiques`, `gravats`, `vegetaux`, `mixte`, `autre`.
- **Volumes :** `sac`, `brouette`, `charrette`, `camion`.
- **Messages des motifs :** voir le tableau §5 du contrat. Pour les motifs anti-triche (`VITESSE_IMPOSSIBLE`, `INONDATION_APPAREIL`), la PWA affiche seulement « À vérifier ». C'est le tableau de bord qui donne le détail.
- **La photo est facultative.** L'écran d'échec du masquage doit exister.
