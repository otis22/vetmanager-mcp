"""Invoice verification follows short pages until an explicit empty page."""

import httpx
import pytest
import respx

from tests import test_stage564_sale_price_range as scenario

pytestmark = pytest.mark.usefixtures("sale_setting_storage")


@pytest.mark.asyncio
@respx.mock
async def test_range_preview_finds_the_row_after_a_short_intermediate_page():
    row, catalogue, put = scenario.mocks()
    offsets = []

    def page(request):
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        entry = scenario.catalogue_row(row)
        rows = [dict(entry, id="35_99_0")] if offset == 0 else [entry] if offset == 1 else []
        return httpx.Response(200, json={"success": True, "data": {"good": rows}})

    catalogue.mock(side_effect=page)
    preview = await scenario.call()
    assert preview["main_price"] == "500" and offsets == [0, 1, 2]
    assert put.call_count == 0


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("continuation", ["failed", "repeated"])
async def test_a_matching_short_page_is_not_complete_evidence(continuation):
    row, catalogue, put = scenario.mocks()

    def page(request):
        offset = int(request.url.params["offset"])
        return httpx.Response(200, json={
            "success": not (offset and continuation == "failed"),
            "data": {"good": [scenario.catalogue_row(row)]},
        })

    catalogue.mock(side_effect=page)
    with pytest.raises(Exception, match="catalogue|unsuccessful|repeat|complete"):
        await scenario.call()
    assert put.call_count == 0
