import argparse
import json
import os
from dotenv import load_dotenv


from arkindex_client import ArkindexUploader
from utilities import format_coco_polygon

load_dotenv()


def main():
    # 1. Configuration des arguments en ligne de commande
    parser = argparse.ArgumentParser(
        description="Arkindex COCO-Mapper : Importez vos annotations COCO vers un corpus Arkindex."
    )

    # Argument obligatoire : le fichier JSON
    parser.add_argument(
        "json_path", type=str, help="Chemin vers le fichier JSON au format MS COCO"
    )
    # Argument optionnel : le Corpus ID (on peut le passer ici ou le laisser dans le .env)
    parser.add_argument(
        "--corpus", type=str, help="UUID du corpus Arkindex (écrase la valeur du .env)"
    )

    args = parser.parse_args()

    # Configuration
    API_URL = os.getenv("API_URL")
    API_TOKEN = os.getenv("ARKINDEX_API_TOKEN")
    CORPUS_ID = args.corpus or os.getenv("CORPUS_ID")
    JSON_PATH = args.json_path

    # Vérifications de sécurité
    if not all([API_URL, API_TOKEN, CORPUS_ID]):
        print(
            "❌ Erreur : Paramètres de connexion manquants (URL, Token ou Corpus ID)."
        )
        return

    if not os.path.exists(JSON_PATH):
        print(f"❌ Fichier JSON introuvable : {JSON_PATH}")
        return

    uploader = ArkindexUploader(API_URL, API_TOKEN)
    print(f"🔍 Vérification des types d'éléments sur Arkindex...")
    arkindex_types = uploader.get_allowed_types(CORPUS_ID)

    # 1. Charger et indexer le JSON COCO pour un accès rapide
    print(f"📖 Lecture du JSON COCO...")
    with open(JSON_PATH, "r") as f:
        data = json.load(f)
    # Créer le mapping des catégories
    category_mapping = {
        cat["id"]: cat["name"].lower().replace(" ", "_") for cat in data["categories"]
    }

    # Validation de sécurité : Est-ce que toutes les catégories COCO existent sur Arkindex ?
    missing_types = []
    for cat_id, slug in category_mapping.items():
        if slug not in arkindex_types:
            missing_types.append(slug)
    if missing_types:
        print("\n❌ ERREUR DE COMPATIBILITÉ :")
        print(
            f"Les types suivants n'existent pas dans le projet Arkindex : {missing_types}"
        )
        print(f"Types autorisés sur votre instance : {sorted(list(arkindex_types))}")
        print(
            "\nAction requise : Créez ces types dans l'admin Arkindex ou renommez vos catégories COCO."
        )
        return  # On arrête tout ici pour éviter les erreurs 400 en boucle

    # Indexation : { "nom_image": [liste_des_annotations] }
    images_info = {img["id"]: img["file_name"] for img in data["images"]}
    anns_by_filename = {}
    for ann in data["annotations"]:
        fname = images_info.get(ann["image_id"])
        if fname:
            anns_by_filename.setdefault(fname, []).append(ann)

    # 2. Parcourir Arkindex par dossier
    folders = uploader.list_folders(CORPUS_ID)

    count_success = 0
    for folder in folders:
        print(f"\n📂 Dossier : {folder['name']}")
        images = uploader.list_images_in_folder(folder["id"])

        for img in images:
            # On cherche les annotations correspondantes par nom de fichier
            image_name = img["name"]
            if image_name in anns_by_filename:
                annotations = anns_by_filename[image_name]
                print(f"  🖼️  {image_name} : Upload de {len(annotations)} polygones...")

                for ann in annotations:
                    # On extrait uniquement le champ 'segmentation' (polygone brut)
                    poly = format_coco_polygon(ann["segmentation"])
                    text = ann.get("texts", "")
                    cat_id = ann.get("category_id")
                    type_slug = category_mapping.get(cat_id)
                    if uploader.upload_annotation(
                        img["id"], poly, text, CORPUS_ID, type_slug
                    ):
                        count_success += 1
            else:
                # Optionnel : loguer les images sans correspondance
                pass

    print(f"\n✅ Terminé ! {count_success} polygones uploadés avec succès.")


if __name__ == "__main__":
    main()
