# Projet IA : le contrôleur de factures

Objectif : publier une V1 en ligne avant le 15 janvier 2027. C'est une preuve de compétence produit et IA, pas un produit commercial.

## Le problème
À partir du 1er septembre 2027, les PME et TPE devront émettre des factures électroniques conformes, avec de nouvelles mentions obligatoires. La plupart ne savent pas si leurs factures actuelles sont conformes, ni ce qu'il faut corriger.

## Utilisateur cible
Le dirigeant de PME ou de TPE, ou son assistant administratif, qui n'a pas de service comptable interne.

## Périmètre de la V1
1. Déposer une facture PDF
2. Laisser l'IA extraire les données : émetteur, client, SIREN et SIRET, numéro, dates, montants HT, TVA et TTC, lignes
3. Contrôler les mentions obligatoires, y compris celles ajoutées par la réforme, avec un verdict pour chacune : présente, absente ou douteuse
4. Afficher un score de conformité et la liste des corrections à faire
5. Exporter les données au format JSON ou CSV

## Hors périmètre (assumé dans le README)
- Génération de Factur-X, UBL ou CII
- Connexion aux plateformes agréées
- Traitement en masse, comptes utilisateurs

## Stack
- Code : Claude Code ou Cursor (pas besoin de savoir coder)
- Interface : Streamlit (Python)
- Extraction : une API de LLM, avec sortie JSON structurée
- Hébergement de la démo : Streamlit Community Cloud
- Code source : GitHub (dépôt public)

## Avant de coder
- [ ] Récupérer la liste officielle des mentions obligatoires sur impots.gouv.fr et la consigner dans le dépôt (fichier `regles.md`)
- [ ] Mener 5 entretiens de 20 minutes avec des comptables ou des dirigeants de PME. Questions : comment ils préparent l'échéance de 2027, ce qui les inquiète, ce qu'ils vérifient aujourd'hui sur une facture
- [ ] Constituer 10 factures de test, fictives ou anonymisées, dont 3 volontairement non conformes

## Prompt de démarrage pour Claude Code
> Je veux construire une application Streamlit en Python. L'utilisateur dépose une facture PDF. L'application extrait le texte, puis appelle un LLM pour en tirer un JSON structuré (émetteur, client, SIREN, numéro, dates, montants, lignes). Elle compare ensuite ce JSON à une liste de mentions obligatoires définie dans regles.md et affiche pour chaque mention : présente, absente ou douteuse, avec un score global et la liste des corrections à faire. Ajoute un bouton d'export JSON et CSV. Le code doit rester simple, commenté en français, avec un fichier requirements.txt et des instructions de déploiement sur Streamlit Community Cloud. Je ne suis pas développeuse : avance pas à pas et explique-moi chaque étape.

## Modèle de README (c'est un document produit)
1. Le problème, en une phrase, avec la date du 1er septembre 2027
2. Pour qui
3. Ce que j'ai appris en entretien (5 entretiens, 3 enseignements)
4. Ce que fait la V1 (démo vidéo et lien)
5. Mes choix de priorisation, et ce que je n'ai pas fait, avec les raisons
6. Les métriques de succès si c'était un vrai produit (taux de factures corrigées, temps gagné)
7. Les prochaines étapes (V2 : génération Factur-X, traitement en masse)
8. Les limites (fiabilité de l'IA, données personnelles)

## Livrables
- [ ] Dépôt GitHub public, avec le README produit
- [ ] Démo en ligne
- [ ] Vidéo de 2 minutes (Loom ou équivalent)
- [ ] Post LinkedIn de lancement
