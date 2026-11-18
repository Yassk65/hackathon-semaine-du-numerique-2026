# Import intelligent NVIDIA et qualité des dossiers

Travailler dans « Hackathon semaine numerique », sur le tableau de bord municipal dans `apps/dashboard` et son API dans `backend`. La PWA terrain déployée sur Render est un service distinct.

Permettre l’import d’un fichier inconnu devant le jury, avec une proposition d’association des colonnes que l’opérateur peut corriger.

## Travail demandé

Inspecter backend/app/ai/llm.py, import_intelligent.py et ImportIntelligent.tsx. Le fournisseur actuellement câblé est Anthropic avec repli par règles. Identifier le modèle NVIDIA exact et le nom de variable utilisés dans les autres projets autorisés. Configurer la clé dans l’environnement privé du backend municipal. Préserver le schéma de validation et le mode hors ligne. Indiquer quel fournisseur a réellement répondu et pourquoi un repli a eu lieu.

Limiter l’exemple transmis au fournisseur aux colonnes nécessaires. Valider avec un fichier synthétique et vérifier que réimporter ne duplique pas les dossiers. Dans FileLaabal.tsx, suivre type et motifs depuis les colonnes importées jusqu’à la fiche, en distinguant libellé tronqué et mauvaise classification.

## Critère de livraison

Tester au moins trois catégories, un doublon et des coordonnées inversées. Prouver un appel NVIDIA réel avec le nom du modèle, puis couper le réseau pour démontrer le repli. Aucun secret dans le navigateur, Git ou les journaux.
