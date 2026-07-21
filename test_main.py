import unittest
import json
import tempfile
from pathlib import Path

from arkindex_client import ArkindexUploader
from main import (
    build_annotations_by_filename,
    build_category_mapping,
    create_mapping_document,
    get_annotation_filenames,
    load_approved_mapping,
    slugify_category,
)


class AnnotationIndexTests(unittest.TestCase):
    def test_source_face_routes_annotations_to_the_correct_side(self):
        images = [
            {
                "id": 10,
                "file_names": {
                    "recto": "folder/document__0001.jpg",
                    "verso": "folder/document__0002.jpg",
                },
            }
        ]
        annotations = [
            {"id": 1, "image_id": 10, "source_face": "verso"},
            {"id": 2, "image_id": 10, "source_id": "recto"},
        ]

        indexed = build_annotations_by_filename(images, annotations)

        self.assertEqual([ann["id"] for ann in indexed["document__0001.jpg"]], [2])
        self.assertEqual([ann["id"] for ann in indexed["document__0002.jpg"]], [1])

    def test_source_face_takes_priority_over_an_incorrect_file_name(self):
        image = {
            "id": 10,
            "file_names": {
                "recto": "folder/document__0001.jpg",
                "verso": "folder/document__0002.jpg",
            },
        }
        annotation = {
            "image_id": 10,
            "source_face": "verso",
            "file_name": "folder/document__0001.jpg",
        }

        self.assertEqual(
            get_annotation_filenames(image, annotation),
            ["folder/document__0002.jpg"],
        )

    def test_annotations_are_assigned_to_each_file_of_a_multi_file_image(self):
        images = [
            {
                "id": 10,
                "file_names": {
                    "recto": "folder/document__0001.jpg",
                    "verso": "folder/document__0002.jpg",
                },
            }
        ]
        annotations = [
            {"id": 1, "image_id": 10, "file_name": "folder/document__0001.jpg"},
            {"id": 2, "image_id": 10, "file_name": "folder/document__0002.jpg"},
        ]

        indexed = build_annotations_by_filename(images, annotations)

        self.assertEqual([ann["id"] for ann in indexed["document__0001.jpg"]], [1])
        self.assertEqual([ann["id"] for ann in indexed["document__0002.jpg"]], [2])

    def test_classic_coco_file_name_remains_supported(self):
        images = [{"id": 10, "file_name": "folder/document.jpg"}]
        annotations = [{"id": 1, "image_id": 10}]

        indexed = build_annotations_by_filename(images, annotations)

        self.assertEqual(indexed["document.jpg"], annotations)


class CategoryMappingTests(unittest.TestCase):
    def test_slugify_category(self):
        self.assertEqual(slugify_category("Légende spéciale"), "legende_speciale")

    def test_known_categories_use_arkindex_aliases(self):
        categories = [
            {"id": 1, "name": "tampon_agence"},
            {"id": 2, "name": "MonkeyOCR Text"},
            {"id": 3, "name": "Titre"},
        ]

        mapping, aliases = build_category_mapping(categories)

        self.assertEqual(
            mapping,
            {1: "stamp_agency", 2: "text_paragraph", 3: "text_titre"},
        )
        self.assertEqual(aliases["monkeyocr_text"], "text_paragraph")

    def test_unknown_category_keeps_normalized_slug(self):
        mapping, aliases = build_category_mapping(
            [{"id": 1, "name": "MonkeyOCR Interline Equation"}]
        )

        self.assertEqual(mapping[1], "monkeyocr_interline_equation")
        self.assertEqual(aliases, {})

    def test_mapping_document_requires_manual_approval(self):
        document = create_mapping_document([{"id": 1, "name": "tampon_agence"}])

        self.assertFalse(document["approved"])
        self.assertEqual(document["mapping"]["tampon_agence"], "stamp_agency")

    def test_unapproved_mapping_is_rejected(self):
        categories = [{"id": 1, "name": "Titre"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.json"
            path.write_text(
                json.dumps({"approved": False, "mapping": {"titre": "text_titre"}}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "n'est pas approuvé"):
                load_approved_mapping(path, categories)

    def test_approved_manual_mapping_is_used(self):
        categories = [{"id": 1, "name": "Titre"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.json"
            path.write_text(
                json.dumps({"approved": True, "mapping": {"titre": "text_zone"}}),
                encoding="utf-8",
            )

            mapping, _ = load_approved_mapping(path, categories)

        self.assertEqual(mapping, {1: "text_zone"})


class FakeClient:
    def __init__(self, children=None):
        self.calls = []
        self.children = children or []

    def paginate(self, operation, **kwargs):
        self.calls.append((operation, kwargs))
        return self.children

    def request(self, operation, **kwargs):
        self.calls.append((operation, kwargs))
        if operation == "CreateElement":
            return {"id": "created-element-id"}


class ElementTypeCreationTests(unittest.TestCase):
    def test_upload_annotation_sends_integer_polygon_coordinates(self):
        uploader = object.__new__(ArkindexUploader)
        uploader.client = FakeClient()

        self.assertTrue(
            uploader.upload_annotation(
                "page-id",
                [[10.2, 20.8], [30.0, 40.4], [50.5, 60.6]],
                "",
                "corpus-id",
                "text_paragraph",
            )
        )

        operation, kwargs = uploader.client.calls[1]
        self.assertEqual(operation, "CreateElement")
        self.assertEqual(kwargs["body"]["polygon"], [[10, 21], [30, 40], [50, 61]])
        self.assertTrue(
            all(
                isinstance(coordinate, int)
                for point in kwargs["body"]["polygon"]
                for coordinate in point
            )
        )

    def test_upload_annotation_adds_source_and_transcription(self):
        uploader = object.__new__(ArkindexUploader)
        uploader.client = FakeClient()

        self.assertTrue(
            uploader.upload_annotation(
                "page-id",
                [[10, 20], [30, 40], [50, 60]],
                "Texte reconnu",
                "corpus-id",
                "text_paragraph",
                "monkeyocr_text",
            )
        )

        create_operation, create_kwargs = uploader.client.calls[1]
        transcription_operation, transcription_kwargs = uploader.client.calls[2]
        self.assertEqual(create_operation, "CreateElement")
        self.assertIn("monkeyocr_text", create_kwargs["body"]["name"])
        self.assertEqual(transcription_operation, "CreateTranscription")
        self.assertEqual(transcription_kwargs["id"], "created-element-id")
        self.assertEqual(
            transcription_kwargs["body"]["text"], "Texte reconnu"
        )

    def test_upload_replaces_an_existing_identical_polygon(self):
        uploader = object.__new__(ArkindexUploader)
        uploader.client = FakeClient(
            children=[
                {
                    "id": "old-element-id",
                    "zone": {
                        # Mêmes sommets, ordre inverse de celui à uploader.
                        "polygon": [[10.0, 20.0], [50, 60], [30, 40], [10, 20]]
                    },
                },
                {"id": "other-element-id", "polygon": [[1, 2], [3, 4], [5, 6]]},
            ]
        )

        self.assertTrue(
            uploader.upload_annotation(
                "page-id",
                [[10, 20], [30, 40], [50, 60]],
                "Nouveau texte",
                "corpus-id",
                "text_paragraph",
                "monkeyocr_text",
            )
        )

        operations = [operation for operation, _ in uploader.client.calls]
        self.assertEqual(
            operations,
            [
                "ListElementChildren",
                "DestroyElement",
                "CreateElement",
                "CreateTranscription",
            ],
        )
        self.assertEqual(uploader.client.calls[1][1]["id"], "old-element-id")

    def test_image_annotations_are_loaded_once_for_multiple_uploads(self):
        uploader = object.__new__(ArkindexUploader)
        uploader.client = FakeClient(
            children=[{"id": "old-element-id", "polygon": [[10, 20], [30, 40]]}]
        )
        existing = uploader.list_annotations_on_image("page-id")

        uploader.upload_annotation(
            "page-id", [[10, 20], [30, 40]], "Premier", "corpus-id",
            "text_paragraph", existing_annotations=existing,
        )
        uploader.upload_annotation(
            "page-id", [[1, 2], [3, 4]], "Second", "corpus-id",
            "text_paragraph", existing_annotations=existing,
        )

        operations = [operation for operation, _ in uploader.client.calls]
        self.assertEqual(operations.count("ListElementChildren"), 1)
        self.assertEqual(operations.count("DestroyElement"), 1)
        self.assertEqual(operations.count("CreateElement"), 2)

    def test_create_element_type_uses_arkindex_color_format(self):
        uploader = object.__new__(ArkindexUploader)
        uploader.client = FakeClient()

        self.assertTrue(
            uploader.create_element_type("corpus-id", "interline_equation")
        )

        operation, kwargs = uploader.client.calls[0]
        self.assertEqual(operation, "CreateElementType")
        self.assertEqual(kwargs["body"]["color"], "808080")
        self.assertEqual(kwargs["body"]["corpus"], "corpus-id")


if __name__ == "__main__":
    unittest.main()
