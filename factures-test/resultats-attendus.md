# Jeu de test : 20 factures fictives

Toutes les entreprises, adresses et numéros sont inventés. Les SIREN et les n° de TVA respectent les clés de contrôle officielles, sauf dans les factures 07 et 12, où les erreurs sont volontaires.

Déposez chaque facture dans l'application et comparez le résultat avec ce tableau.

| Fichier | Ce qu'elle teste | Score attendu | Dépôt sur une plateforme | Ce que l'application doit signaler |
|---|---|---|---|---|
| 01-conforme-services | Prestation de services complète | 100 % | Prête | Rien |
| 02-conforme-biens-2-taux | Vente de produits à deux taux de TVA (5,5 % et 20 %), livrés à une autre adresse | 100 % | Prête | Rien. La TVA lue doit être la somme des deux taux : 176,99 € |
| 03-conforme-micro-entrepreneur | Entrepreneur individuel sans TVA (mention « art. 293 B du CGI ») : le seul n° de TVA est celui du client | 100 % | Prête | Rien. Le motif d'exonération est reconnu |
| 04-conforme-mixte-tva-debits | Fourniture et pose (opération mixte), option pour la TVA sur les débits | 100 % | Prête | Rien |
| 05-conforme-dates-en-lettres | Dates écrites « 1er mars 2027 » | 100 % | Prête | Rien |
| 06-non-conforme-ancien-modele | Facture d'avant la réforme | 74 % | Rejetée | 6 absentes : pénalités de retard, indemnité de 40 €, SIREN du client, nature de l'opération, n° de TVA du client, pays |
| 07-non-conforme-siren-faux | SIREN du vendeur mal recopié | 87 % | Rejetée | 2 douteuses : SIREN du vendeur et n° de TVA. 2 absentes : SIREN et n° de TVA du client |
| 08-non-conforme-calcul-faux | Total TTC erroné | 93 % | À vérifier | 1 douteuse : totaux (HT + TVA ≠ TTC). 1 absente : date d'échéance |
| 09-non-conforme-minimale | Facture très incomplète | 57 % | Rejetée | 10 absentes, dont la forme juridique, les conditions de paiement, le SIREN et le n° de TVA du client |
| 10-conforme-deux-pages | Facture de 30 lignes sur 2 pages | 100 % | Prête | Rien. Les totaux sont lus en page 2 : 20 625,00 € HT |
| 11-facture-scannee-sans-texte | PDF qui n'est qu'une image | – | – | Message « Ce PDF ne contient pas de texte lisible » |
| 12-champs-incorrects | Toutes les mentions sont présentes, mais plusieurs valeurs sont fausses | 80 % | À vérifier | 9 douteuses, détaillées ci-dessous |
| 13-conforme-avoir | Avoir en montants négatifs, avec la facture d'origine | 100 % | Prête | Rien. Les conditions de paiement absentes sont « À vérifier », sans pénalité |
| 14-conforme-acompte | Facture d'acompte de 30 % | 100 % | Prête | Rien. La date de prestation, pas encore connue, est « À vérifier » |
| 15-conforme-solde-apres-acompte | Facture finale, acompte de la facture 14 déduit | 100 % | Prête | Rien. Total TTC 4 800,00 €, net à payer 3 360,00 € |
| 16-conforme-remises-et-frais | Remise de 10 % sur une ligne, remise globale et frais de port | 100 % | Prête | Rien. Total HT lu après remise : 1 484,00 € |
| 17-non-conforme-avoir-sans-reference | Avoir qui ne cite pas la facture corrigée | 95 % | Prête | 1 absente : référence de la facture d'origine (hors données ★) |
| 18-non-conforme-remise-et-acompte-faux | Remise et acompte mal calculés | 92 % | À vérifier | 4 douteuses, détaillées ci-dessous |
| 19-conforme-regles-entreprise | Les 23 données facultatives des Paramètres sont présentes | 100 % | Prête | Rien, même avec toutes les cases cochées : 23 règles sur 23 |
| 20-conforme-sans-numero-de-commande | « N° de commande : » laissé vide, contrat présent | 100 % | Prête | Rien sans case cochée. Avec « N° de bon de commande » et « N° de contrat » : 1 règle sur 2, le bon de commande est à ajouter |

« Dépôt sur une plateforme » : pendant la période de transition, une facture déposée en PDF sur une plateforme est convertie en données structurées. La plateforme en extrait les données essentielles (★) et refuse la facture s'il en manque une. Source : fiche FNFE-MPE « Les données requises ».

## Facture 12 : les 9 erreurs, une par une

Chaque erreur fait passer la mention concernée en « Douteuse ».

| Champ | Ce qui est écrit | Pourquoi c'est faux |
|---|---|---|
| Date d'émission | 31/02/2027 | Le 31 février n'existe pas |
| SIREN du vendeur | 957 318 463 | La clé de contrôle ne passe pas (le bon numéro finit par 2) |
| N° de TVA du vendeur | FR 59 957318463 | La clé « 59 » ne correspond pas au SIREN écrit |
| SIREN du client | 871 023 959 | La clé de contrôle ne passe pas |
| N° de TVA du client | FR 41 871023959 | La clé « 41 » ne correspond pas au SIREN écrit |
| Totaux | 3 230 + 612 = 3 802 € | Le vrai total vaut 3 842 € |
| Ligne « Étagères en hêtre » | 8 × 45,00 € = 410,00 € | 8 × 45 = 360 € |
| TVA à 20 % | 612,00 € | 20 % de 3 230 € = 646 € |
| Échéance | 15/01/2027 | Elle tombe avant la date d'émission (comparée au 28/02/2027, faute de 31 février) |

## Facture 18 : les 4 erreurs, une par une

| Champ | Ce qui est écrit | Pourquoi c'est faux |
|---|---|---|
| Remise | 1 600 - 100 = 1 450 € HT | Le vrai total vaut 1 500 € |
| Net à payer | 1 740 - 500 = 1 340 € | Le vrai net à payer vaut 1 240 € |
| Ligne « Déplacement » | Pas de taux de TVA | Chaque ligne doit porter son taux |
| Facture d'acompte | AC-2027-0020, sans date | Il faut citer le numéro et la date |

## À savoir

- Les règles de l'entreprise (Paramètres) ne changent jamais le score, qui ne porte que sur les mentions légales. Les scores du tableau valent donc avec ou sans cases cochées.
- Limite connue : une donnée facultative est reconnue à son libellé (« Bon de commande », « Contrat n° »…). Un libellé très inhabituel peut ne pas être reconnu.
- Limite connue : la 1re adresse e-mail lue est attribuée au vendeur, la 2e à l'acheteur.
- La référence de la facture d'origine est exigée sur un avoir, ou quand un acompte est déduit. Elle ne l'est pas sur la facture d'acompte elle-même.
- L'unité de mesure manquante est signalée « À vérifier » et ne baisse pas le score : elle est exigée dans le fichier électronique, seulement conseillée sur la facture. Les factures 01 à 12 n'en ont pas.
- Limite connue : avec une remise globale et plusieurs taux de TVA, la TVA par taux n'est pas recalculée, car la répartition de la remise n'est pas écrite sur la facture.
- Les mentions « le cas échéant » (adresse de livraison, TVA sur les débits, motif d'exonération, remises et frais…) apparaissent en « À vérifier » quand elles ne sont pas trouvées. Elles ne comptent dans le score que lorsqu'on sait qu'elles s'appliquent : trouvées sur la facture, ou exigées par son contenu (une ligne à 0 % de TVA exige un motif d'exonération).
- Le pays n'est reconnu que seul en fin de ligne (« France » ou « 64100 Bayonne, France »), pour ne pas confondre « route d'Espagne » avec un pays.
- Limite connue : si le SIREN du vendeur est faux et que celui du client est juste, l'application prend le SIREN du client pour celui du vendeur. C'est pourquoi la facture 07 ne contient pas de SIREN client.
