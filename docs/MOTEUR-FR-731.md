# Traduction des publications dans la 7.3.1

## Choix du modèle

Le relais conserve **Llama 3.3 70B Instruct FP8 Fast** sur Workers AI. Cloudflare documente son [mode JSON avec schéma](https://developers.cloudflare.com/workers-ai/features/json-mode/). Le même appel permet de synthétiser les changements et de traduire intégralement les consignes. Le choix privilégie la continuité avec les textes déjà validés et la vérification des marqueurs. Le débit réel et la qualité relative des modèles dépendent du contenu et des conditions d'inférence.

Les [tarifs Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) donnent les coefficients suivants. La dernière colonne est une projection pour une requête hypothétique de 1 000 jetons en entrée et 300 en sortie, arrondie au centième.

| Modèle | Entrée, neurones par million | Sortie, neurones par million | Schéma JSON documenté | Neurones projetés |
| --- | ---: | ---: | --- | ---: |
| Llama 3.3 70B Instruct FP8 Fast | 26 668 | 204 805 | Oui | 88,11 |
| Llama 4 Scout 17B 16E Instruct | 24 545 | 77 273 | Hors de la liste de référence | 47,73 |
| Mistral Small 3.1 24B Instruct | 31 876 | 50 488 | Hors de la liste de référence | 47,02 |

La comparaison se limite à trois modèles référencés dans le [catalogue](https://developers.cloudflare.com/workers-ai/models/). L'absence d'une variante dans la liste du mode JSON ne prouve pas une incompatibilité. Certaines références tarifaires plus anciennes, notamment Llama 3.1 8B, n'ont plus de fiche active dans le catalogue consulté. Aucune bascule vers un fournisseur tiers ne se déclenche sur les publications. L'allocation gratuite publiée est de 10 000 neurones par jour pour le compte, renouvelée à minuit UTC. Les estimations internes ne permettent pas de connaître la consommation des autres Workers.

## Fonctionnement

Le mode automatique compte les caractères Unicode du texte source, avant nettoyage des titres. Les valeurs par défaut restent réglables.

| Taille | Traitement |
| --- | --- |
| Moins de 1 500 caractères | Traduction intégrale |
| 1 500 à 3 000 inclus | Traduction détaillée en français simple |
| Plus de 3 000 | Résumé directement en français |

Les passages reconnus comme français sont conservés sans inférence. Un résumé explicitement demandé peut condenser un texte entièrement français. Le traitement ne mélange pas deux puces de langues différentes reconnues dans une même rubrique. La reconnaissance de la langue reste heuristique, surtout pour les fragments ambigus et les phrases bilingues.

Les consignes, dépendances, incompatibilités et mises en garde reconnues gardent un traitement intégral. L'original reste accessible. Chaque lot demande un objet JSON à clés imposées et garde ses contrôles locaux. Si un nom de fichier ou un numéro reconnu manque dans un passage descriptif condensé, le relais reprend la référence originale. Il conserve les traductions valides d'un lot partiel pour éviter de les redemander. La clé de chaque passage inclut le texte et le traitement applicable, indépendamment du numéro de publication.

## Diagnostic sans texte privé

Les compteurs de refus de `translateBatch` portent uniquement sur les passages rejetés. Une erreur de format de lot peut affecter plusieurs passages. Les nombres de refus, d'appels et de publications sont donc distincts.

| Code | Contrôle en cause |
| --- | --- |
| `schema` | Objet JSON inutilisable, clés inconnues ou génération structurée impossible |
| `missing` | Valeur absente, vide ou de type inattendu |
| `markers` | Marqueurs obligatoires manquants, déformés, réordonnés ou dupliqués |
| `instructions` | Conditions, obligations, opérations sensibles ou sens de l'action |
| `language` | Texte inchangé ou indices de réponse restée en anglais |
| `length` | Longueur incohérente ou lot trop grand |
| `content` | Contenu dangereux, information ajoutée ou réponse trop générique |

Le diagnostic ne journalise ni les requêtes ni les réponses. Les anciennes erreurs agrégées sous `invalid` ne permettent pas d'attribuer rétrospectivement un motif exact à chaque rejet.

Depuis `mobile/`, lancer `node --test tests/french731.test.mjs tests/summary72.test.mjs tests/cloud71.test.mjs`. Ces tests locaux utilisent des réponses fictives. Pour chronométrer le service, mesurer séparément l'attente de la file, l'inférence sur un laboratoire autorisé et l'affichage sur l'appareil, en distinguant les résultats en cache.
