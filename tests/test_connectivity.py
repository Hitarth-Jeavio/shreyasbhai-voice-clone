import unittest
from importlib.util import find_spec
from unittest.mock import patch

from scripts.check_mobile import routes


def rule(port, target):
    return {
        "Web": {
            f"test.ts.net:{port}": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{target}/"}}}
        }
    }


class Routes(unittest.TestCase):
    def test_foreground(self):
        config = {"Foreground": {"a": rule(8443, 7861), "b": rule(9443, 7880)}}
        self.assertEqual(
            routes(config), {("8443", "http://127.0.0.1:7861"), ("9443", "http://127.0.0.1:7880")}
        )

    def test_empty(self):
        self.assertEqual(routes({"Web": None, "Foreground": None}), set())


@unittest.skipUnless(find_spec("dotenv"), "Live or mobile environment required")
class Startup(unittest.IsolatedAsyncioTestCase):
    async def test_does_not_pair_until_both_routes_exist(self):
        from app.host import wait_serve

        config = {"Foreground": {"a": rule(8443, 7861), "b": rule(9443, 7880)}}
        with (
            patch("app.host.status", side_effect=[rule(8443, 7861), config]) as status,
            patch("app.host.probe", return_value="timeout"),
            patch("app.host.asyncio.sleep"),
        ):
            await wait_serve("test.ts.net", [])
            self.assertEqual(status.call_count, 2)

    async def test_first_route_can_wait_for_approval_alone(self):
        from app.host import wait_serve

        with (
            patch("app.host.status", side_effect=[{}, rule(8443, 7861)]),
            patch("app.host.probe", return_value="connection failed") as probe,
            patch("app.host.asyncio.sleep"),
        ):
            await wait_serve("test.ts.net", [], first_only=True)
            probe.assert_called_once_with("https://test.ts.net:8443/")

    async def test_existing_route_not_launched_again(self):
        from unittest.mock import AsyncMock

        from app.host import ensure_route

        launch = AsyncMock()
        data = {"Foreground": {"existing": rule(8443, 7861)}}
        with patch("app.host.status", return_value=data):
            await ensure_route("cli", "test.ts.net", 8443, 7861, launch)
            launch.assert_not_awaited()
            await ensure_route("cli", "test.ts.net", 9443, 7880, launch)
            launch.assert_awaited_once_with("cli", "serve", "--https=9443", "http://127.0.0.1:7880")

    async def test_duplicate_exits_after_second_listener_starts(self):
        from unittest.mock import Mock

        from app.host import check_children

        duplicate = Mock(returncode=1)
        active = Mock(returncode=None)
        children = [duplicate, active]
        managed = {duplicate: (8443, 7861), active: (9443, 7880)}
        data = {"Foreground": {"a": rule(8443, 7861), "b": rule(9443, 7880)}}
        with patch("app.host.status", return_value=data):
            await check_children(children, managed, "test.ts.net")
        self.assertEqual(children, [active])
        active.returncode = 1
        with (
            patch("app.host.status", return_value={}),
            self.assertRaisesRegex(RuntimeError, "9443"),
        ):
            await check_children(children, managed, "test.ts.net")

    def test_unrelated_and_public_routes_rejected(self):
        from app.host import matching_route

        for data in (
            rule(8443, 9000),
            {"AllowFunnel": {"test.ts.net:8443": True}},
            {"TCP": {"8443": {"TCPForward": "localhost:1234"}}},
        ):
            with self.assertRaises(RuntimeError):
                matching_route(data, "test.ts.net", 8443, "http://127.0.0.1:7861")
