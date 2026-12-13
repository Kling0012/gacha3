"""テキストエントリー作成リクエスト（TextEntryCreate）のラベル長。"""


async def _create_text_entry(client, token, project_id, label):
    return await client.post(
        f"/api/projects/{project_id}/files/text",
        json={"label": label, "content": "example-content"},
        headers={"Authorization": f"Bearer {token}"},
    )


class TestTextEntryLabelLength:
    async def test_text_entry_label_over_255_returns_422(
        self, client, test_project, test_user_token
    ):
        response = await _create_text_entry(
            client, test_user_token, test_project.id, "a" * 256
        )

        assert response.status_code == 422

    async def test_text_entry_label_exactly_255_is_accepted(
        self, client, test_project, test_user_token
    ):
        response = await _create_text_entry(
            client, test_user_token, test_project.id, "a" * 255
        )

        assert response.status_code == 201
