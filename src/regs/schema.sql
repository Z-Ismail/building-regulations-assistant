CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS passages (
    id              text PRIMARY KEY,
    document        text NOT NULL,
    page            text NOT NULL,      -- the number printed on the page
    pdf_page        int  NOT NULL,      -- the page's position in the file, for links
    kind            text NOT NULL,
    refs            text[] NOT NULL,
    heading         text NOT NULL,
    text            text NOT NULL,
    effective_from  date,
    effective_until date,
    embedding       vector(384) NOT NULL
);

-- No vector index on purpose: with a few thousand passages an exact scan takes milliseconds and,
-- unlike an approximate index, never misses a neighbour.

-- Postgres's own text ranking ignores how rare a word is, so "guarding" counts no more than
-- "building". Keeping the counts here lets the word search use BM25, which does weigh rarity.
CREATE TABLE IF NOT EXISTS words (
    word    text NOT NULL,
    passage text NOT NULL REFERENCES passages ON DELETE CASCADE,
    times   int  NOT NULL,
    length  int  NOT NULL,              -- words in the whole passage
    PRIMARY KEY (word, passage)
);
