# Arkindex COCO-Uploader

Synchronisation d'annotations polygonales entre MS COCO et Arkindex

Ce mini-projet permet d'importer massivement des annotations géométriques (polygones) et textuelles depuis un fichier au format MS COCO vers une instance privée d'Arkindex.

L'outil ne se contente pas d'envoyer des données : il valide la compatibilité des classes, respecte la hiérarchie des dossiers et crée des sous-éléments typés pour chaque annotation.

## Fonctionnalités

* **Validation de schéma** : Vérifie que les catégories du JSON COCO existent en tant que "Element Types" dans votre projet Arkindex avant tout upload.
* **Hiérarchie Intelligente** : Crée des éléments enfants (ex: text_line, stamp_agency) rattachés à leurs pages parentes.
* **Nettoyage Automatique** : Supprime les points dupliqués consécutifs pour respecter les contraintes strictes de la base de données Arkindex.
* **Mapping Dynamique** : Convertit les catégories historiques (par exemple `tampon_agence`) vers les slugs Arkindex (`stamp_agency`).
* **Création des nouveaux types** : Crée automatiquement dans le corpus les catégories qui n'ont aucun équivalent connu.
* **Interface CLI** : Utilisation simple via ligne de commande avec gestion des arguments.

## Installation

1.  **Cloner le dépôt** :
    ```bash
    git clone https://github.com/votre-compte/arkindex-coco-uploader.git
    cd arkindex-coco-uploader
    ```

2.  **Installer les dépendances** (via Poetry ou pip) :
    ```bash
    poetry install
    ```

3.  **Configurer les variables d'environnement** :
    Créez un fichier `.env` à la racine du projet :
    ```env
    API_URL=https://pictoria-doc.huma-num.fr <- exemple avec l'instance picoria
    ARKINDEX_API_TOKEN=votre_token_personnel
    CORPUS_ID=votre_uuid_de_corpus
    ```


## Utilisation

Le script parcourt les dossiers de votre projet, identifie les images par leur nom de fichier et leur assigne les polygones correspondants trouvés dans le JSON.

### Commande de base
```bash
poetry run python main.py chemin/vers/votre_annotation.json
```

Au premier lancement, aucun upload n'est effectué. Le script crée
`chemin/vers/votre_annotation.json.mapping.json` avec une première proposition :

```json
{
  "approved": false,
  "mapping": {
    "tampon_agence": "stamp_agency",
    "monkeyocr_text": "text_paragraph"
  }
}
```

Vérifiez ou modifiez les valeurs de `mapping`, remplacez `false` par `true`,
puis relancez la même commande. Le script refuse toute création de type et tout
upload tant que le mapping n'est pas approuvé.

Un autre emplacement peut être choisi avec `--mapping mon_mapping.json`.

### Forcer un Corpus ID spécifique
```bash
poetry run python main.py data.json --corpus xxxx-yyyy-zzzzz....
```

### Désactiver la création automatique des types
```bash
poetry run python main.py data.json --no-create-missing-types
```

La première proposition est construite depuis `CATEGORY_ALIASES` dans `main.py`.
Par exemple, `tampon_censure` devient `stamp_censure`,
`monkeyocr_text` devient `text_paragraph` et `monkeyocr_title` devient
`text_titre`. Une catégorie sans correspondance conserve son slug normalisé et
est créée automatiquement dans Arkindex.

---

## Structure des Données
Pour que l'import fonctionne, l'outil attend une structure COCO standard augmentée du champ `texts` pour la transcription :

```json
{
  "images": [{"id": 1, "file_name": "IMG_001.jpg"}],
  "categories": [{"id": 1, "name": "text_line"}],
  "annotations": [
    {
      "image_id": 1,
      "category_id": 1,
      "segmentation": [[x1, y1, x2, y2, ...]],
      "texts": "Contenu de la ligne de texte"
    }
  ]
}
```
