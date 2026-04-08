# Arkindex COCO-Uploader

Synchronisation d'annotations polygonales entre MS COCO et Arkindex

Ce mini-projet permet d'importer massivement des annotations géométriques (polygones) et textuelles depuis un fichier au format MS COCO vers une instance privée d'Arkindex.

L'outil ne se contente pas d'envoyer des données : il valide la compatibilité des classes, respecte la hiérarchie des dossiers et crée des sous-éléments typés pour chaque annotation.

## Fonctionnalités

* **Validation de schéma** : Vérifie que les catégories du JSON COCO existent en tant que "Element Types" dans votre projet Arkindex avant tout upload.
* **Hiérarchie Intelligente** : Crée des éléments enfants (ex: text_line, stamp_agency) rattachés à leurs pages parentes.
* **Nettoyage Automatique** : Supprime les points dupliqués consécutifs pour respecter les contraintes strictes de la base de données Arkindex.
* **Mapping Dynamique** : Convertit les IDs de catégories COCO en slugs Arkindex personnalisés.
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

### Forcer un Corpus ID spécifique
```bash
poetry run python main.py data.json --corpus xxxx-yyyy-zzzzz....
```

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
