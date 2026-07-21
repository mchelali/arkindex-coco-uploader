import argparse
import json
import os
import re
import unicodedata
from dotenv import load_dotenv


from arkindex_client import ArkindexUploader
from utilities import format_coco_polygon

load_dotenv()


# Correspondances entre les catégories historiques des fichiers COCO et les
# slugs déjà utilisés dans Arkindex.
CATEGORY_ALIASES = {
    "tampon": "stamp_other",
    "titre": "text_titre",
    "date": "text_date",
    "legende": "text_legend",
    "tampon_agence": "stamp_agency",
    "tampon_autre": "stamp_other",
    "tampon_censure": "stamp_censure",
    "tampon_journal": "stamp_journal",
    "monkeyocr_text": "text_paragraph",
    "monkeyocr_title": "text_titre",
}


def slugify_category(name):
    """Transforme un nom de catégorie COCO en slug Arkindex."""
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_name).strip("_")


def build_category_mapping(categories, slug_mapping=None):
    """Construit le mapping {category_id: arkindex_slug}."""
    mapping = {}
    aliases_used = {}
    for category in categories:
        source_slug = slugify_category(category["name"])
        if slug_mapping is None:
            target_slug = CATEGORY_ALIASES.get(source_slug, source_slug)
        else:
            if source_slug not in slug_mapping:
                raise ValueError(f"Catégorie absente du mapping : {source_slug}")
            target_slug = slug_mapping[source_slug]
            if not isinstance(target_slug, str) or not target_slug.strip():
                raise ValueError(f"Type Arkindex invalide pour : {source_slug}")
            target_slug = slugify_category(target_slug)
        mapping[category["id"]] = target_slug
        if source_slug != target_slug:
            aliases_used[source_slug] = target_slug
    return mapping, aliases_used


def create_mapping_document(categories):
    """Prépare une proposition de mapping qui devra être approuvée manuellement."""
    proposed_mapping = {}
    for category in categories:
        source_slug = slugify_category(category["name"])
        proposed_mapping[source_slug] = CATEGORY_ALIASES.get(source_slug, source_slug)
    return {
        "approved": False,
        "mapping": proposed_mapping,
    }


def load_approved_mapping(mapping_path, categories):
    """Charge et valide un fichier de mapping approuvé par l'utilisateur."""
    with open(mapping_path, "r", encoding="utf-8") as mapping_file:
        document = json.load(mapping_file)

    if document.get("approved") is not True:
        raise ValueError(
            "Le mapping n'est pas approuvé. Corrigez-le puis définissez "
            '"approved": true.'
        )
    if not isinstance(document.get("mapping"), dict):
        raise ValueError("Le champ 'mapping' doit être un objet JSON.")

    return build_category_mapping(categories, document["mapping"])


def get_image_filenames(image):
    """Retourne tous les fichiers rattachés à une image COCO logique."""
    filenames = image.get("file_names", image.get("file_name"))
    if isinstance(filenames, dict):
        filenames = filenames.values()
    elif isinstance(filenames, str):
        filenames = [filenames]
    elif not isinstance(filenames, (list, tuple, set)):
        return []

    return [filename for filename in filenames if isinstance(filename, str)]


def get_annotation_filenames(image, annotation):
    """Détermine le ou les fichiers sources réels d'une annotation."""
    file_names = image.get("file_names")

    # Dans les documents multivues, ces identifiants indiquent la face source
    # (recto, verso, other...) et sont plus fiables que le seul image_id.
    if isinstance(file_names, dict):
        for key in ("source_id", "source_face", "side", "face"):
            source_id = annotation.get(key)
            if source_id is not None:
                source_filename = file_names.get(str(source_id).lower())
                if isinstance(source_filename, str):
                    return [source_filename]

    # Certaines variantes fournissent directement le fichier source.
    for key in ("source_file_name", "file_name"):
        filename = annotation.get(key)
        if isinstance(filename, str):
            return [filename]

    # D'autres ne fournissent que le nom de l'image source sans extension.
    source_image = annotation.get("source_image")
    if isinstance(source_image, str):
        normalized_source = re.sub(r"[^a-z0-9]", "", source_image.lower())
        matches = [
            filename
            for filename in get_image_filenames(image)
            if re.sub(
                r"[^a-z0-9]",
                "",
                os.path.splitext(os.path.basename(filename))[0].lower(),
            )
            == normalized_source
        ]
        if matches:
            return matches

    return get_image_filenames(image)


def build_annotations_by_filename(images, annotations):
    """Indexe les annotations sous le nom du fichier auquel elles s'appliquent.

    Certains exports représentent un document recto-verso (ou multipage) par une
    seule entrée ``images``. Dans ce cas, ``file_names`` contient plusieurs
    fichiers et chaque annotation indique son fichier cible dans ``file_name``.
    """
    images_by_id = {image["id"]: image for image in images}
    annotations_by_filename = {}

    for annotation in annotations:
        image = images_by_id.get(annotation.get("image_id"))
        if image is None:
            continue
        target_filenames = get_annotation_filenames(image, annotation)

        for filename in target_filenames:
            # Arkindex expose généralement le nom, sans le chemin COCO.
            basename = os.path.basename(filename.replace("\\", "/"))
            annotations_by_filename.setdefault(basename, []).append(annotation)

    return annotations_by_filename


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
    parser.add_argument(
        "--mapping",
        type=str,
        help="Chemin du mapping JSON à approuver (par défaut : <json_path>.mapping.json)",
    )
    parser.add_argument(
        "--no-create-missing-types",
        action="store_true",
        help="Ne pas créer automatiquement les types sans équivalent dans Arkindex",
    )

    args = parser.parse_args()

    # Configuration
    API_URL = os.getenv("API_URL")
    API_TOKEN = os.getenv("ARKINDEX_API_TOKEN")
    CORPUS_ID = args.corpus or os.getenv("CORPUS_ID")
    JSON_PATH = args.json_path
    MAPPING_PATH = args.mapping or f"{JSON_PATH}.mapping.json"

    if not os.path.exists(JSON_PATH):
        print(f"❌ Fichier JSON introuvable : {JSON_PATH}")
        return

    # 1. Charger et indexer le JSON COCO pour un accès rapide
    print(f"📖 Lecture du JSON COCO...")
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Aucun upload ou changement Arkindex ne peut avoir lieu avant l'approbation.
    if not os.path.exists(MAPPING_PATH):
        with open(MAPPING_PATH, "w", encoding="utf-8") as mapping_file:
            json.dump(
                create_mapping_document(data["categories"]),
                mapping_file,
                ensure_ascii=False,
                indent=2,
            )
            mapping_file.write("\n")
        print(f"📝 Proposition de mapping créée : {MAPPING_PATH}")
        print(
            'Vérifiez les correspondances, définissez "approved" à true, '
            "puis relancez exactement la même commande."
        )
        return

    try:
        category_mapping, aliases_used = load_approved_mapping(
            MAPPING_PATH, data["categories"]
        )
    except (OSError, json.JSONDecodeError, ValueError) as e:
        print(f"❌ Mapping non approuvé ou invalide ({MAPPING_PATH}) : {e}")
        return

    print(f"✅ Mapping approuvé : {MAPPING_PATH}")

    if aliases_used:
        print("🔄 Correspondances de catégories appliquées :")
        for source, target in sorted(aliases_used.items()):
            print(f"   {source} → {target}")

    # Vérifications de connexion uniquement après l'approbation du mapping.
    if not all([API_URL, API_TOKEN, CORPUS_ID]):
        print(
            "❌ Erreur : Paramètres de connexion manquants (URL, Token ou Corpus ID)."
        )
        return

    uploader = ArkindexUploader(API_URL, API_TOKEN)
    print(f"🔍 Vérification des types d'éléments sur Arkindex...")
    arkindex_types = uploader.get_allowed_types(CORPUS_ID)

    # Validation de sécurité : Est-ce que toutes les catégories COCO existent sur Arkindex ?
    missing_types = sorted(set(category_mapping.values()) - arkindex_types)

    if missing_types and not args.no_create_missing_types:
        print(f"🆕 Création des nouveaux types Arkindex : {missing_types}")
        creation_errors = []
        for slug in missing_types:
            if uploader.create_element_type(CORPUS_ID, slug):
                arkindex_types.add(slug)
            else:
                creation_errors.append(slug)
        missing_types = creation_errors

    if missing_types:
        print("\n❌ ERREUR DE COMPATIBILITÉ :")
        print(
            f"Les types suivants n'existent pas dans le projet Arkindex : {missing_types}"
        )
        print(f"Types autorisés sur votre instance : {sorted(list(arkindex_types))}")
        print(
            "\nAction requise : vérifiez vos droits de création de types, créez-les "
            "dans l'admin Arkindex ou ajoutez une correspondance dans CATEGORY_ALIASES."
        )
        return  # On arrête tout ici pour éviter les erreurs 400 en boucle

    # Indexation : { "nom_fichier": [liste_des_annotations] }. Une image COCO
    # logique peut ici correspondre à plusieurs fichiers (recto-verso/pages).
    anns_by_filename = build_annotations_by_filename(
        data["images"], data["annotations"]
    )

    # 2. Parcourir Arkindex par dossier
    folders = uploader.list_folders(CORPUS_ID)

    count_success = 0
    for folder in folders:
        print(f"\n📂 Dossier : {folder['name']}")
        images = uploader.list_images_in_folder(folder["id"])

        for img in images:
            # On cherche les annotations correspondantes par nom de fichier
            image_name = os.path.basename(img["name"].replace("\\", "/"))
            if image_name in anns_by_filename:
                annotations = anns_by_filename[image_name]
                print(f"  🖼️  {image_name} : Upload de {len(annotations)} polygones...")

                # Une seule lecture de la plateforme par image. Cette liste est
                # ensuite mise à jour localement après chaque remplacement.
                existing_annotations = uploader.list_annotations_on_image(img["id"])
                seen_annotations = set()

                for ann in annotations:
                    # On extrait uniquement le champ 'segmentation' (polygone brut)
                    poly = format_coco_polygon(ann["segmentation"])
                    # Selon l'export COCO, la transcription est stockée dans
                    # ``text`` ou dans l'ancien champ ``texts``.
                    text = ann.get("text", ann.get("texts", ""))
                    source = ann.get("text_type") or ann.get("source")
                    cat_id = ann.get("category_id")
                    type_slug = category_mapping.get(cat_id)
                    annotation_key = (
                        tuple(tuple(point) for point in uploader.normalize_polygon(poly)),
                        type_slug,
                        text,
                        source,
                    )
                    if annotation_key in seen_annotations:
                        print("   ⏭️  Annotation identique du JSON ignorée")
                        continue
                    seen_annotations.add(annotation_key)
                    if uploader.upload_annotation(
                        img["id"],
                        poly,
                        text,
                        CORPUS_ID,
                        type_slug,
                        source,
                        existing_annotations,
                    ):
                        count_success += 1
            else:
                # Optionnel : loguer les images sans correspondance
                pass

    print(f"\n✅ Terminé ! {count_success} polygones uploadés avec succès.")


if __name__ == "__main__":
    main()
