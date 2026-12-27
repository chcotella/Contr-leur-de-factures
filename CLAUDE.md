# Contrôleur de factures

## Le projet
Prototype qui contrôle la conformité d'une facture PDF avec les mentions obligatoires françaises, dont les 4 nouvelles mentions de la facturation électronique (émission obligatoire pour les PME et TPE au 1er septembre 2027).
C'est un projet portfolio pour une candidature à un poste produit (Product Ops, PM). Il doit rester simple, lisible et démontrable en 2 minutes.

## Qui je suis
Je ne suis pas développeuse. J'ai un profil conseil et produit.
- Explique en français, en phrases courtes, sans jargon (ou avec le jargon expliqué).
- Après chaque modification, résume en 3 lignes maximum ce qui a changé et pourquoi.

## Architecture (ne pas changer sans me demander)
Deux versions qui appliquent les mêmes règles. Toute modification des règles doit être faite dans les deux.

Version Python (principale, destinée à Streamlit Community Cloud) :
- `app.py` : application Streamlit en un seul fichier, commentée en français.
- `requirements.txt` : streamlit et pypdf (lecture du PDF). Rien d'autre sans me demander.
- `MENTIONS` (en haut de `app.py`) : la liste des 29 mentions contrôlées et leurs règles, en 3 groupes (classiques, nouvelles mentions de la réforme, données exigées pour la facture électronique). C'est le cœur métier.
- `CODES` : le code EN 16931 de chaque mention (BT-1, BT-2…). `PLATEFORME` : les données essentielles (★) qui donnent le verdict « dépôt sur une plateforme » (prête, à vérifier, rejetée).
- Une mention « le cas échéant » ne compte dans le score que si l'on sait qu'elle s'applique (trouvée, ou exigée, par exemple un motif d'exonération quand une ligne est à 0 %). « À vérifier » ne compte jamais : le cas échéant, ou sans objet (conditions de paiement sur un avoir).
- `analyse(text)` : le contrôle par mots-clés et les contrôles de cohérence (clé SIREN, clé TVA, HT + TVA = TTC, quantité × prix unitaire = montant de ligne, taux × base = TVA, date d'émission qui existe, échéance après l'émission, remises et frais, TTC - acompte = net à payer).
- `METIER` et `regles_of(text, coches)` : les 23 données facultatives que l'utilisateur coche une fois dans « ⚙️ Paramètres » (n° de commande, contrat, IBAN…), en 6 groupes. Elles s'affichent à part et ne changent pas le score légal. Choix gardé dans l'adresse de la page (Streamlit) ou dans le navigateur (web).
- 4 onglets, dans cet ordre : « 1 · Comprendre la réforme » (compte à rebours, calendrier, champs obligatoires, changements, amendes ; contenu vérifié le 27/12/2026), « 2 · Suis-je prêt ? Les étapes à respecter » (4 étapes à cocher : plateforme, logiciel, modèle de facture, données clients, puis un bloc facultatif hors décompte : `FACULTATIF`, 9 points sur les process, les données et l'équipe, et la liste des champs de `METIER`), « 3 · Vérifier les données manquantes de ma facture » (présentation des 3 étapes, puis dépôt, résultat, points à cocher qui composent le message à copier) et « 4 · Vérifier mon référentiel client » (fichier clients en CSV).
- `analyse_clients(texte)` (JS : `analyseClients`) : SIREN, n° de TVA, adresse, pays et doublons, ligne par ligne, avec export des lignes à corriger. Exemple dans `EXEMPLE_CLIENTS` : 3 clients sans problème, 4 à corriger, 1 à vérifier. Ne modifie pas le fichier et ne vérifie pas que l'entreprise existe.
- Sous le titre : le « pourquoi » (factures émises uniquement : être prêt, moins de refus et rejets, former les équipes, nettoyer les fichiers, adresse de routage). L'onglet 1 est fait de 7 questions dépliables (calendrier, champs obligatoires, changements, données propres et adresse de routage, risques, fonctionnement de l'outil, conservation des données ; cette dernière réponse diffère entre les deux versions). La liste des champs est unique, rangée par thème, avec les repères « Nouveau » et « fichier électronique » (`CHAMPS` dans `app.py`, HTML écrit en dur dans `index.html`). Les informations importantes doivent se lire d'un coup d'œil.
- Style : garder le nôtre. verifier-facture.fr sert d'inspiration pour la pédagogie et le déroulé, pas pour le style.
- `type_of(t)` : facture, avoir ou facture d'acompte. Un avoir, ou un acompte déduit, exige la référence de la facture d'origine.
- Pas encore d'analyse IA : prévue en V2, avec une clé d'API.
- Lancer en local : `.venv\Scripts\streamlit run app.py` (environnement Python dans `.venv`, Python 3.15 via Python Install Manager).

Version web (secours, d'origine) :
- `index.html` (HTML, CSS et JavaScript ensemble), sans framework ni backend.
- Lecture du PDF : pdf.js 3.11.174 chargé depuis cdnjs.
- `MENTIONS` et `analyse(text)` entre `/*core*/` et `/*endcore*/`. Le bouton « Analyse IA » ne fonctionne que dans la version hébergée sur claude.ai.

## Jeu de test
- `factures-test/` : 20 factures PDF fictives et `resultats-attendus.md` (score et alertes attendus pour chacune).
- Après toute modification des règles, vérifier que les 20 factures donnent toujours le résultat attendu, dans les deux versions.

## Règles de travail
- Une tâche à la fois. Si ma demande est floue ou grosse, propose d'abord un plan court et attends mon accord.
- Modifie le minimum de lignes nécessaire. Ne réécris pas ce qui marche.
- Ne lis que les parties du fichier utiles à la tâche.
- N'ajoute ni fichier, ni dépendance, ni fonctionnalité que je n'ai pas demandés.
- Ne touche jamais au README.md : c'est moi qui l'écris.
- Après une modification qui marche, propose un commit avec un message court en français.

## Sources réglementaires
- Mentions obligatoires : https://entreprendre.service-public.gouv.fr/vosdroits/F31808
- Données de facture : https://www.impots.gouv.fr/facturation-electronique-donnees-de-facture
- Fiche FNFE-MPE « Factures B2B domestiques, les données requises » (février 2024), dans le dossier : `2024-02-23-FNFE-MPE-FICHE-4-Les-donnees-obligatoires-VF.pdf`. Codes EN 16931 et liste des données essentielles (★) pour le dépôt PDF.
- Textes : Code général des impôts, annexe II, art. 242 nonies A ; Code de commerce, art. L441-9.

## Backlog (pas encore fait)
- Générer une facture Factur-X (PDF lisible avec ses données structurées).
- Calculer les sanctions en cas de non-conformité.
- Analyse IA en Python.
- Historique des factures contrôlées (reporté : choisir où le garder).
