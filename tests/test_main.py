import contextlib
import io
import subprocess
import unittest
from unittest import mock

import main

TEXT = "mark'\n\\! ls\n$$ {{ 7 * 7 }} */ ü"
TEMPLATES = main.script_root() / "templates" / "query"


def render(db_type, mode, search, replace):
    return main.render_sql(db_type, mode, search, replace, TEMPLATES)


class RenderTest(unittest.TestCase):
    def test_no_part_of_the_texts_stands_in_the_script(self):
        for db_type in ("mariadb", "postgres"):
            for mode, replace in (("search", None), ("replace", TEXT[::-1])):
                with self.subTest(db_type=db_type, mode=mode):
                    script = render(db_type, mode, TEXT, replace)
                    for text in filter(None, (TEXT, replace)):
                        self.assertIn(f"'{text.encode().hex()}'", script)
                        for line in filter(None, text.splitlines()):
                            self.assertNotIn(line, script)

class ClientTest(unittest.TestCase):
    def start(self, *arguments, environment=None, typed=None):
        """
        arguments: Command line after the program name.
        environment: Variables the program sees.
        typed: Password the person types, None when nobody is asked.
        """
        output = io.StringIO()
        with (
            mock.patch.object(subprocess, "run") as run,
            mock.patch("getpass.getpass", side_effect=[typed] if typed else AssertionError("asked")),
            mock.patch.dict("os.environ", environment or {}, clear=True),
            mock.patch("sys.argv", ["dbsr", "-d", "shop", "-s", "old", *arguments]),
            contextlib.redirect_stdout(output),
        ):
            main.main()
        return run.call_args, output.getvalue()

    def test_the_container_gets_the_password_from_the_environment(self):
        for db_type, name in (("postgres", "PGPASSWORD"), ("mariadb", "MYSQL_PWD")):
            with self.subTest(db_type=db_type):
                call, output = self.start("-t", db_type, "-p", "s3cret", "-c", "box")
                command = call.args[0]
                self.assertEqual(command[:6], ["docker", "exec", "-i", "-e", name, "box"])
                self.assertEqual(call.kwargs["env"][name], "s3cret")
                self.assertNotIn("s3cret", " ".join(command) + output)

    def test_a_local_postgres_run_takes_the_script_from_its_input(self):
        call, _ = self.start("-p", "s3cret")
        self.assertEqual(call.args[0][-2:], ["-f", "-"])
        self.assertEqual(call.kwargs["input"], render("postgres", "search", "old", None).encode())

    def test_the_password_comes_from_the_variable_when_none_is_given(self):
        call, _ = self.start("-t", "mariadb", environment={"DB_PASSWORD": "s3cret"})
        self.assertEqual(call.kwargs["env"]["MYSQL_PWD"], "s3cret")

    def test_the_password_is_asked_for_when_nothing_names_it(self):
        call, _ = self.start("-t", "mariadb", typed="s3cret")
        self.assertEqual(call.kwargs["env"]["MYSQL_PWD"], "s3cret")

    def test_a_given_password_wins_over_the_variable(self):
        call, _ = self.start("-t", "mariadb", "-p", "given", environment={"DB_PASSWORD": "other"})
        self.assertEqual(call.kwargs["env"]["MYSQL_PWD"], "given")


if __name__ == "__main__":
    unittest.main()
