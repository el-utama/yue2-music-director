import unittest
from unittest.mock import patch
from yue2_music_director.mcp import endpoint,configured_endpoint,Client,MCPIdentityError,MODERN,LEGACY


class MCPTests(unittest.TestCase):
    def test_loopback(self):
        self.assertEqual(endpoint('http://localhost:1234/mcp'),'http://localhost:1234/mcp')
        self.assertEqual(endpoint('http://127.0.0.1:8791/mcp'),'http://127.0.0.1:8791/mcp')
        self.assertEqual(endpoint('http://[::1]:8791/mcp'),'http://[::1]:8791/mcp')
    def test_nonlocal_rejected(self):
        for address in ('https://example.com/mcp','http://localhost@evil.com/mcp',
                        'http://192.168.1.10/mcp','http://127.0.0.1/',
                        'http://localhost/mcp?token=private'):
            with self.subTest(address=address):
                with self.assertRaises(ValueError):endpoint(address)
    def test_rpc_requires_matching_integer_response_id(self):
        for bad in (None, True, "1", 1.0, 2):
            with self.subTest(bad=bad):
                client=Client("http://localhost:1234/mcp")
                payload={"jsonrpc":"2.0","result":{"ok":True}}
                if bad is not None:
                    payload["id"]=bad
                with patch.object(client,"_post",return_value=payload) as post:
                    with self.assertRaises(MCPIdentityError):
                        client.rpc("tools/list")
                    post.assert_called_once()
        client=Client("http://localhost:1234/mcp")
        with patch.object(client,"_post",return_value={"id":1,"result":{"ok":True}}):
            self.assertEqual(client.rpc("tools/list"),{"ok":True})

    def test_modern_and_legacy_negotiation_identity(self):
        client=Client("http://localhost:1234/mcp")
        with patch.object(client,"_post",return_value={"id":1,"result":{"supportedVersions":[MODERN]}}):
            self.assertIs(client.connect(),client)
            self.assertEqual(client.era,"modern")
        client=Client("http://localhost:1234/mcp")
        with patch.object(client,"_post",return_value={"id":8,"result":{"supportedVersions":[MODERN]}}) as post:
            with self.assertRaises(MCPIdentityError):
                client.connect()
            post.assert_called_once()
        client=Client("http://localhost:1234/mcp")
        with patch.object(client,"_post",side_effect=[
            {"id":1,"error":{"code":-32601}},
            {"id":2,"result":{"protocolVersion":LEGACY}},None]) as post:
            self.assertIs(client.connect(),client)
            self.assertEqual(client.era,"legacy")
            self.assertEqual(post.call_count,3)
        client=Client("http://localhost:1234/mcp")
        with patch.object(client,"_post",side_effect=[
            {"id":1,"error":{"code":-32601}},
            {"id":7,"result":{"protocolVersion":LEGACY}}]) as post:
            with self.assertRaises(MCPIdentityError):
                client.connect()
            self.assertEqual(post.call_count,2)

    def test_no_implicit_endpoint(self):
        import unittest.mock
        with unittest.mock.patch.dict('os.environ',{},clear=True):
            with self.assertRaises(ValueError):configured_endpoint(None)


if __name__=='__main__':unittest.main()
