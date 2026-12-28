import unittest

import server


class QuestionTests(unittest.TestCase):
    def test_topic(self):
        for question, topic in (
            ("who is the  ranbir kapoor wife", "ranbir kapoor"),
            ("Who is the hero of Ala Vaikunthapurramuloo?", "Ala Vaikunthapurramuloo"),
            ("What is the history of Tirupati?", "Tirupati"),
        ):
            self.assertEqual(server.wiki_topic(question), topic)

    def test_best_line(self):
        chunks = [{"title": "Ranbir Kapoor", "content": "He is an actor. He married Alia Bhatt in 2022."}]
        self.assertEqual(server.best_line("who is ranbir kapoor wife", chunks), "He married Alia Bhatt in 2022.")


if __name__ == "__main__":
    unittest.main()
