import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

from boundary import ResearchHost, Scope
from research import catalog, handle, render


class HostTests(unittest.TestCase):
    def setUp(self):
        self.time = 0
        self.host = ResearchHost(lambda: self.time)
        self.where = Scope("A", "P", "C", "web")
        self.body = {"question": "CRP"}

    def test_scope(self):
        for field in ["environment", "principal", "conversation", "transport"]:
            wrong = replace(self.where, **{field: "telegram" if field == "transport" else "B"})
            grant = self.host.issue(self.where)
            with self.assertRaises(PermissionError):
                self.host.respond(grant, wrong, self.body)
            with self.assertRaises(PermissionError):
                self.host.respond(grant, self.where, self.body)

    def test_expiry_revocation_and_foreign_host(self):
        g = self.host.issue(self.where)
        with self.assertRaises(PermissionError):
            ResearchHost().respond(g, self.where, self.body)
        self.time = 30
        with self.assertRaises(PermissionError):
            self.host.respond(g, self.where, self.body)
        g = self.host.issue(self.where)
        self.host.revoke(g)
        with self.assertRaises(PermissionError):
            self.host.respond(g, self.where, self.body)

    def test_race(self):
        grant = self.host.issue(self.where)

        def use(_):
            try:
                return bool(self.host.respond(grant, self.where, self.body))
            except PermissionError:
                return False

        with ThreadPoolExecutor(max_workers=12) as pool:
            self.assertEqual(sum(pool.map(use, range(100))), 1)

    def test_parity(self):
        for card in catalog().values():
            body = {"question": card["question"], "technical": True}
            data = handle(body)
            for channel in ("web", "telegram", "omega"):
                scope = replace(self.where, transport=channel)
                output = self.host.respond(self.host.issue(scope), scope, body)
                if channel == "omega":
                    output = json.loads(output)
                self.assertEqual(output, render(data) if channel == "telegram" else data)

    def test_no_authority_from_message(self):
        for field in ("context", "scope", "approve", "reply_to", "grant", "file", "learn"):
            with self.assertRaises(ValueError):
                self.host.respond(self.host.issue(self.where), self.where, {**self.body, field: True})
        with self.assertRaises(ValueError):
            handle({"question": " " * 501 + "CRP"})

    def test_parallel_queries(self):
        def run(i):
            scope = replace(self.where, principal=str(i))
            question = "save canary-" + str(i) + (" HbA1c" if i % 2 else " CRP")
            output = self.host.respond(self.host.issue(scope), scope, {"question": question})
            self.assertNotIn("canary", str(output))
            self.assertEqual(output["results"][0]["sources"][0]["id"], "a1c" if i % 2 else "crp")

        with patch("socket.socket", side_effect=AssertionError), patch(
            "sqlite3.connect", side_effect=AssertionError
        ), ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(run, range(512)))
        self.assertFalse(self.host._active)
