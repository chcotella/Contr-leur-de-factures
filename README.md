# Contrôleur de factures

**Un MVP pour aider les TPE et PME à comprendre la réforme de la facturation électronique et à savoir si leurs factures sont prêtes.**

### 👉 [Essayer la démo en ligne](https://amzhbh4qbpe3f6yrnvxappe.streamlit.app/)

Sans compte, avec une facture d'exemple. Si l'application est en veille, cliquez sur le bouton de réveil et patientez un instant.

[![Résultat du contrôle d'une facture : score de 76 %, verdict de dépôt et points à corriger](capture.jpg)](https://amzhbh4qbpe3f6yrnvxappe.streamlit.app/)

**En bref**
- **Le problème :** au 1er septembre 2027, les TPE et PME devront émettre des factures électroniques. Une donnée absente ou fausse peut suffire à bloquer une facture.
- **La réponse :** expliquer la réforme, contrôler 29 mentions sur une facture PDF, puis donner un message de correction à copier.
- **Mon rôle :** cadrage, choix produit, priorités et tests d'usage. Je ne suis pas développeuse : le code est écrit par une IA (Claude Code).
- **Où j'en suis :** la première version est en ligne. La prochaine étape est d'écouter des utilisateurs.

## Le problème

Depuis le 1er septembre 2026, toutes les entreprises doivent pouvoir recevoir des factures électroniques. Au 1er septembre 2027, les TPE et PME devront aussi les émettre pour leurs ventes à d'autres entreprises françaises, avec 4 nouvelles mentions obligatoires. Un PDF envoyé par e-mail ne suffira plus.

Un dirigeant sans service comptable, ou la personne qui fait ses factures, se pose alors trois questions :

- Qu'est-ce qui change pour moi, et quand ?
- Mes factures actuelles passeraient-elles ?
- Que dois-je corriger en premier ?

## Ce que fait le MVP

L'outil porte uniquement sur les factures **émises** (les ventes).

| Onglet | Ce que l'utilisateur obtient |
|---|---|
| **1 · La réforme** | 7 questions à déplier : calendrier, champs obligatoires, amendes, adresse de routage, conservation des données… |
| **2 · Suis-je prêt ?** | 4 étapes à cocher, puis 9 conseils facultatifs sur les process, les données et l'équipe |
| **3 · Ma facture** | Un score de conformité, un verdict sur le dépôt en plateforme et un message de correction à copier |
| **4 · Mes clients** | Les SIREN, n° de TVA, adresses et doublons à corriger, avec un export |
| **⚙️ Paramètres** | 23 données facultatives à cocher si l'entreprise les exige : n° de commande, contrat, IBAN… |

Le contrôle vérifie la présence des mentions, mais aussi leur cohérence : clé du SIREN, calcul de la TVA, totaux, dates.

### La démo en 2 minutes

1. Onglet 1 : ouvrir une question pour voir ce qui change.
2. Onglet 3 : cliquer sur « Pas de facture ? Essayer avec un exemple ».
3. Lire le score, puis décocher les points à ignorer : le message à copier se met à jour.
4. Onglet 4 : analyser le fichier clients d'exemple.

Pour aller plus loin, le dossier [`factures-test`](factures-test/) contient 20 factures fictives à déposer. La 01 est conforme, la 06 utilise un modèle d'avant la réforme et la 12 contient 9 erreurs.

## Mes choix produit

| Choix | Pourquoi |
|---|---|
| **Des règles explicites plutôt qu'une IA pour contrôler** | Sur un sujet réglementaire, chaque verdict doit être explicable et identique d'une fois à l'autre |
| **Expliquer avant de contrôler** | Un score n'aide pas si l'on ne comprend pas la réforme |
| **Un verdict « douteuse », entre présente et absente** | Une mention peut être là, mais fausse : un SIREN mal recopié, par exemple |
| **Ne pas pénaliser ce qui ne s'applique pas** | Une mention « le cas échéant » ne doit pas faire baisser le score à tort |
| **Séparer ce que la loi exige de ce que l'entreprise exige** | Un code service absent peut faire refuser une facture pourtant conforme. Ces règles se règlent à part et ne changent pas le score légal |
| **Finir par un message à copier** | L'utilisateur repart avec une action, pas seulement un constat |
| **Inclure le fichier clients** | Le SIREN du client devient obligatoire : une facture juste part d'un fichier propre |

**Ce que j'ai laissé de côté**
- **Générer une facture électronique** (Factur-X, UBL ou CII) : le MVP aide d'abord à comprendre et à contrôler.
- **Se connecter aux plateformes agréées** : trop lourd pour valider l'utilité de l'outil.
- **Les comptes utilisateurs et le traitement en masse** : inutiles pour un premier diagnostic.

## Le process, avant et après

Une facture refusée est rarement un problème de facture seule. L'erreur vient souvent d'une étape précédente : un fichier client incomplet, une exigence connue d'une seule personne. J'ai donc regardé toute la chaîne, pas seulement le document.

| Étape | Situation de départ (hypothèse) | Process cible | Appui de l'outil |
|---|---|---|---|
| **1. Données client** | Corrigées au fil de l'eau | Nettoyées avant de facturer | Onglet 4 |
| **2. Exigences du client** | Connues de quelques personnes | Règles écrites et partagées | ⚙️ Paramètres |
| **3. Contrôle** | Relecture à l'œil | Les mêmes contrôles pour chaque facture, avant l'envoi | Onglet 3 |
| **4. Correction** | E-mails dispersés | Un message type, envoyé à la bonne personne | Message à copier |
| **5. Suivi des rejets** | Traités au cas par cas | Causes comptées, puis corrigées à la source | Pas encore couvert |

La situation de départ reste à confirmer lors des entretiens utilisateurs.

### Et pour un grand compte ?

Dans un grand groupe, la logique reste la même, mais le process change d'échelle :

| Sujet | Ce qu'il faudrait prévoir |
|---|---|
| **Volumes** | Un contrôle automatique de toutes les factures, où une personne ne traite que les anomalies |
| **Plusieurs entités** | Un socle de règles commun, avec des règles propres à chaque société |
| **Exigences des clients** | Des règles par client : n° de commande, code service, contrat |
| **Rôles et validation** | Qui modifie une règle, qui corrige une facture, qui valide, avec un historique |
| **Outils existants** | Un lien avec le logiciel comptable et la plateforme agréée, sans dépôt manuel |
| **Pilotage** | Le taux de rejet, les causes principales et le délai de correction, par entité |

Je commencerais par une seule entité, pour mesurer les rejets et ajuster les règles avant de généraliser.

## Comment j'ai travaillé avec l'IA

J'ai tenu le rôle produit, et Claude Code a écrit le code.

1. **Cadrer.** J'ai d'abord écrit un cahier des charges : problème, cible, périmètre et hors périmètre.
2. **Fixer les règles du jeu.** Un fichier d'instructions ([`CLAUDE.md`](CLAUDE.md)) impose à l'IA une tâche à la fois, un plan avant les gros changements et aucun ajout non demandé.
3. **Partir de sources fiables.** J'ai fourni la fiche FNFE-MPE sur les données requises. Les dates et les amendes ont été vérifiées sur des sites officiels.
4. **Avancer par petits lots.** À chaque version, j'ai réagi à l'écran et réorienté : parcours par étapes, checklist réduite de 6 à 4 étapes, règles facultatives déplacées dans les Paramètres, explication de la réforme placée avant le contrôle.
5. **Contrôler.** L'IA a créé 20 factures fictives, avec un [résultat attendu](factures-test/resultats-attendus.md) pour chacune : score, verdict et alertes. Au 27 décembre 2026, les 20 donnent le résultat attendu.

## Les limites

- L'outil n'a été testé que sur des factures fictives. Il reste à le confronter à de vraies factures.
- Les factures scannées ne sont pas lues : le PDF doit contenir du texte.
- La lecture se fait par mots-clés. Une présentation très inhabituelle peut tromper l'outil.
- Il vérifie qu'un SIREN est bien formé, pas que l'entreprise existe.
- C'est un outil pédagogique : il ne remplace pas l'avis d'un expert-comptable.

## Et ensuite

**La prochaine étape : écouter des utilisateurs.** Je n'ai pas encore mené d'entretiens. J'en prévois 5, de 20 minutes, avec des dirigeants de TPE ou PME et des comptables, pour savoir comment ils préparent l'échéance de 2027, ce qui les inquiète et ce qu'ils vérifient aujourd'hui sur une facture.

**Ce que je mesurerais :**
- la part des factures corrigées après un premier contrôle ;
- la part des utilisateurs qui savent dire ce qu'il leur reste à faire ;
- le taux de fausses alertes.

**Les pistes pour la V2 :**
- une analyse par IA pour les factures aux présentations variées ;
- la génération d'un exemple de facture Factur-X, pour montrer à quoi elle ressemble ;
- une estimation des sanctions encourues ;
- un historique des factures contrôlées.

## Lancer le projet sur son ordinateur

Il faut Python installé sur l'ordinateur.

```
pip install -r requirements.txt
streamlit run app.py
```

| Fichier | Rôle |
|---|---|
| `app.py` | L'application principale (Python et Streamlit) |
| `index.html` | Une version web de secours, avec les mêmes règles |
| `factures-test/` | Les 20 factures fictives et leurs résultats attendus |

## Sources

- [Service-Public : mentions obligatoires sur une facture](https://entreprendre.service-public.gouv.fr/vosdroits/F31808)
- [impots.gouv.fr : données de facture](https://www.impots.gouv.fr/facturation-electronique-donnees-de-facture)
- [economie.gouv.fr : calendrier de la réforme](https://www.economie.gouv.fr/tout-savoir-sur-la-facturation-electronique-pour-les-entreprises)
- [FNFE-MPE](https://fnfe-mpe.org) : fiche « Les données requises » (février 2024)
- Code général des impôts, annexe II, art. 242 nonies A ; Code de commerce, art. L441-9
