import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
import pandas as pd


@dataclass
class QualityThresholds:
    min_tokens: int = 5
    min_alpha_ratio: float = 0.45
    max_suspicious_ratio: float = 0.20
    low_quality_score: float = 0.55


class DocumentCleaner:
    """Rule-based cleaner for noisy scholarly text plus lightweight quality scoring."""

    def __init__(self, thresholds: QualityThresholds | None = None, stopwords_config_path: str | None = None):
        self.thresholds = thresholds or QualityThresholds()

        self.suspicious_tokens = {
            "mml",
            "ttttusepackage",
            "ttttbegin",
            "ttttsetlength",
            "documentclass",
            "msonormaltable",
            "pagination",
            "rowband",
            "colband",
            "qformat",
            "withdrawalpolicy",
            "scipost",
        }

        self.artifact_hints = {
            "mml",
            "mrow",
            "preview",
            "citation",
            "reprint",
            "permission",
            "abstractcitation",
            "exportriscitation",
            "nquantity",
            "nphysical",
            "nbsp",
            "homenew",
            "onlinecurrent",
            "librariansreprints",
            "view informationhttps",
            "tex",
            "italic",
            "ensuremath",
            "msonormaltable",
            "qformat",
            "table content",
            "front matter",
            "back matter",
            "summary available",
            "present summary",
            "book review",
            "book notice",
            "editorial board",
            "special issue",
            "innehållsförteckning",
            "spis treści",
            "strona tytułowa",
            "resumen",
            "resumo",
            "resumé",
            "abstrak",
            "keyword",
            "isbn",
            "issn",
            "pp",
            "pages",
            "seiten",
            "abbildungen",
            "tafeln",
            "reviewed by",
            "recension zu",
        }

        self.artifact_phrases = {
            "book reviews abstract",
            "book notice",
            "content preview",
            "preview provided",
            "provided access",
            "higher education abstracts publishes abstracts exclusively",
            "view full article",
            "get pdf",
            "save pdf",
            "save pdf action button",
            "an abstract is not available for this content",
            "please use the get access link above",
            "available in full text",
            "available with full text",
            "full text available",
            "see full text",
            "please see the full text",
            "full text pdf",
            "full text pdf file",
            "not available",
            "access link",
            "link information",
            "matter available",
            "save action",
            "action button",
            "abstract not available",
            "without abstract",
            "apresentação",
            "weekly abstracting",
            "volume completo",
            "delivering concise",
            "concise information",
            "information glance",
            "description exportriscitationcitation",
            "abstractcitation referencesmore",
            "citationstrack citationspermissionsreprints",
            "editorial",
            "editorial board",
            "table content",
            "content table",
            "download full",
            "download full contents",
            "download contents",
            "full contents",
            "index index",
            "special issue",
            "front matter",
            "back matter",
            "notes contributors",
            "list notes",
            "contributors",
            "preface",
            "foreword",
            "ficha catalográfica",
            "normas autores",
            "instruções autores",
            "diretrizes autores",
            "pedoman penulisan",
            "dewan redaksi",
            "daftar redaksi",
            "sumário",
            "folha rosto",
            "edição completa",
            "resumé",
            "intet resumé",
            "summary available",
            "present summary",
            "require summary",
            "summary presentation",
            "sammanfattning saknas",
            "findes resumé",
            "abstrak tersedia",
            "membutuhkan abstrak",
            "abstrak jurnal",
            "table matières",
            "texte résumé",
            "vorhanden available",
            "previews available",
            "innehållsförteckning titelblad",
            "titelblad innehållsförteckning",
            "spis treści",
            "strona tytułowa",
            "treści strony",
            "weekly abstracting",
            "cheminform weekly",
            "abstracting service",
            "oxford academic",
            "google scholar",
            "pubmed google",
            "hiring available",
            "cma snapshots",
            "icai cma",
            "ub ac",
            "ac id",
            "referenceadd description",
            "options onfacebooktwitterwechatlinked",
            "onfacebooktwitterwechatlinked",
            "ключові слова",
            "ключевые слова",
            "διατίθεται περίληψη",
            "περίληψη available",
            "listado títulos",
            "títulos bibliográficos",
            "dissertações defendidas",
            "resumos dissertações",
            "resumos teses",
            "teses dissertações",
            "file lengkap",
            "hard copy",
            "kajian pustaka",
            "guide authors",
            "authors publishers",
            "ukrainian translation",
            "medicine nlm",
            "lighter side",
            "side medicine",
            "front daftar",
            "susunan dewan",
            "daftar susunan",
            "isbn",
            "issn",
            "reviewed by",
            "recension zu",
            "reviews of books",
            "book review",
            "book reviews",
            "pp",
            "pages",
            "seiten",
            "abbildungen",
            "tafeln",
        }

        config_terms = self._load_config_stopwords(stopwords_config_path)
        self._merge_artifact_terms_from_config(config_terms)

        self.boilerplate_patterns = [
            re.compile(r"\b(author correction|erratum|corrigendum|retraction|withdrawn)\b", re.IGNORECASE),
            re.compile(r"\b(information for authors|prospective authors|guidelines for authors)\b", re.IGNORECASE),
            re.compile(r"\b(table of contents|front matter|cover image|cover page|complete issue)\b", re.IGNORECASE),
            re.compile(r"\bthis is a review of\b", re.IGNORECASE),
            re.compile(r"\bbook\s+reviews?\s+abstract\b", re.IGNORECASE),
            re.compile(r"\bpp\.?\s*[xivlcdm0-9]+\s*\+\s*[0-9]+\b", re.IGNORECASE),
            re.compile(r"\b(all\s+in\s+one\s+file)\b", re.IGNORECASE),
            re.compile(r"\b(back matter|cover)\b.*\b(vol\.?|volume)\b", re.IGNORECASE),
            re.compile(r"\bavailable\s+(in|with)\s+full\s+text\b", re.IGNORECASE),
            re.compile(r"\b(full\s+text\s*(pdf|pdf\s+file)|see\s+full\s+text|please\s+see\s+the\s+full\s+text)\b", re.IGNORECASE),
            re.compile(r"\bfull\s+text\s+available\s+at\b", re.IGNORECASE),
            re.compile(r"\bhigher\s+education\s+abstracts\s+publishes\s+abstracts\s+exclusively\b", re.IGNORECASE),
            re.compile(r"\b(view\s+full\s+article|get\s+pdf|save\s+pdf)\b", re.IGNORECASE),
            re.compile(r"\ban\s+abstract\s+is\s+not\s+available\s+for\s+this\s+content\b", re.IGNORECASE),
            re.compile(r"\bplease\s+use\s+the\s+get\s+access\s+link\s+above\b", re.IGNORECASE),
            re.compile(r"\b(download\s+full\s+contents|download\s+contents|full\s+contents)\b", re.IGNORECASE),
            re.compile(r"\b(summary\s+available|present\s+summary|require\s+summary|summary\s+presentation)\b", re.IGNORECASE),
            re.compile(r"\b(table\s+content|content\s+table|table\s+of\s+content)\b", re.IGNORECASE),
            re.compile(r"\b(front\s+matter|back\s+matter|special\s+issue|preface|foreword|notes\s+contributors)\b", re.IGNORECASE),
            re.compile(r"\b(normas\s+autores|instru[cç][õo]es\s+autores|diretrizes\s+autores|guide\s+authors|pedoman\s+penulisan)\b", re.IGNORECASE),
            re.compile(r"\b(daftar\s+redaksi|dewan\s+redaksi|susunan\s+dewan|spis\s+tre[śs]ci|strona\s+tytu[łl]owa)\b", re.IGNORECASE),
            re.compile(r"\b(weekly\s+abstracting|cheminform\s+weekly|abstracting\s+service|delivering\s+concise|information\s+glance)\b", re.IGNORECASE),
            re.compile(r"\b(google\s+scholar|oxford\s+academic|pubmed\s+google|hiring\s+available|cma\s+snapshots|icai\s+cma)\b", re.IGNORECASE),
            re.compile(r"\b(isbn|issn)\b", re.IGNORECASE),
            re.compile(r"\b(reviewed\s+by|reviews?\s+of\s+books?|book\s+review|recension\s+zu)\b", re.IGNORECASE),
        ]

        self.identifier_patterns = [
            re.compile(r"\b(?:isbn|issn)\s*(?::|\.|#)?\s*(?:1[03]\s*)?(?:[0-9xX][0-9xX\-\s]{7,}[0-9xX])\b", re.IGNORECASE),
            re.compile(r"\b\d{1,4}\s*(?:pp|p|pages|seiten|s\.)\b", re.IGNORECASE),
            re.compile(r"\b(?:pp|p|pages|seiten|s\.)\s*\d{1,4}\b", re.IGNORECASE),
            re.compile(r"\b(?:vol\.?|volume|band|bände)\s*\d{1,4}\b", re.IGNORECASE),
            re.compile(r"\b\d{2,4}\s*(?:abbildungen|fig\.?|figs\.?|tables?|tafeln|maps?)\b", re.IGNORECASE),
        ]

        self.cleaning_patterns: List[Tuple[re.Pattern, str]] = [
            # Remove html/xml fragments and latex commands that frequently leak from raw exports.
            (re.compile(r"<[^>]+>"), " "),
            (re.compile(r"</?p>|/p\b", re.IGNORECASE), " "),
            (re.compile(r"\\[a-zA-Z]+(?:\n)?(?:\{[^{}]*\})*"), " "),
            (re.compile(r"\$[^$]+\$"), " "),
            (re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE), " "),
            (re.compile(r"doi:\s*\S+", re.IGNORECASE), " "),
            # Remove bibliographic identifier strings commonly found in reviews and listings.
            (re.compile(r"\b(?:isbn|issn)\s*(?::|\.|#)?\s*(?:1[03]\s*)?(?:[0-9xX][0-9xX\-\s]{7,}[0-9xX])\b", re.IGNORECASE), " "),
            (re.compile(r"\b\d{1,4}\s*(?:pp|p|pages|seiten|s\.)\b", re.IGNORECASE), " "),
            (re.compile(r"\b(?:pp|p|pages|seiten|s\.)\s*\d{1,4}\b", re.IGNORECASE), " "),
            (re.compile(r"\b(?:vol\.?|volume|band|bände)\s*\d{1,4}\b", re.IGNORECASE), " "),
            (re.compile(r"\b\d{2,4}\s*(?:abbildungen|fig\.?|figs\.?|tables?|tafeln|maps?)\b", re.IGNORECASE), " "),
            (re.compile(r"\bnbsp\b;?", re.IGNORECASE), " "),
            (re.compile(r"â€“|â€”|â€", re.IGNORECASE), " "),
            # Strip common mojibake fragments from broken UTF-8/Latin-1 decoding.
            (re.compile(r"(?:ð[\w]+|ñ[\w]+|å[\w]+|æ[\w]+|ç[\w]+)", re.IGNORECASE), " "),
            (re.compile(r"&[a-z]+;", re.IGNORECASE), " "),
            (re.compile(r"[_=~`^|]"), " "),
            (re.compile(r"\s+"), " "),
        ]

        # Unicode-aware tokenization to score multilingual corpora consistently.
        self.word_re = re.compile(r"[^\W\d_]{2,}", re.UNICODE)

    def _load_config_stopwords(self, stopwords_config_path: str | None) -> List[str]:
        if stopwords_config_path:
            config_path = Path(stopwords_config_path)
        else:
            config_path = Path(__file__).resolve().parent.parent / "config" / "stopwords.config"

        if not config_path.exists():
            return []

        return [
            line.strip().casefold()
            for line in config_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]

    def _is_artifact_term(self, term: str) -> bool:
        # Heuristic: include config terms that look like metadata/citation/markup artifacts.
        term = term.casefold()
        if any(char.isdigit() for char in term):
            return True
        if any(hint in term for hint in self.artifact_hints):
            return True

        boilerplate_tokens = {
            "summary",
            "resumen",
            "resumo",
            "resumé",
            "abstrak",
            "abstract",
            "table",
            "contents",
            "front matter",
            "back matter",
            "redaksi",
            "editorial",
            "contributors",
            "preface",
            "foreword",
            "spis treści",
            "innehållsförteckning",
            "isbn",
            "issn",
            "review",
            "recension",
            "pages",
            "seiten",
            "abbildungen",
        }
        return any(token in term for token in boilerplate_tokens)

    def _merge_artifact_terms_from_config(self, config_terms: List[str]) -> None:
        for term in config_terms:
            if not self._is_artifact_term(term):
                continue

            if " " in term:
                self.artifact_phrases.add(term)
            else:
                self.suspicious_tokens.add(term)

    def clean_text(self, text: str) -> str:
        text = str(text)
        for pattern, replacement in self.cleaning_patterns:
            text = pattern.sub(replacement, text)
        return text.strip()

    def _score_text(self, text: str) -> Tuple[str, float, str]:
        text_lower = text.casefold()
        tokens = [t.casefold() for t in self.word_re.findall(text)]
        token_count = len(tokens)

        if token_count == 0:
            return "drop", 0.0, "empty_after_cleaning"

        letters = sum(ch.isalpha() for ch in text)
        chars = max(len(text), 1)
        alpha_ratio = letters / chars
        unique_ratio = len(set(tokens)) / token_count
        suspicious_hits = sum(1 for token in tokens if token in self.suspicious_tokens)
        phrase_hits = sum(1 for phrase in self.artifact_phrases if phrase in text_lower)
        identifier_hits = sum(1 for pattern in self.identifier_patterns if pattern.search(text))
        suspicious_ratio = (suspicious_hits + (2 * phrase_hits) + (1.5 * identifier_hits)) / token_count

        reasons: List[str] = []
        if token_count < self.thresholds.min_tokens:
            reasons.append("too_few_tokens")
        if alpha_ratio < self.thresholds.min_alpha_ratio:
            reasons.append("low_alpha_ratio")
        if suspicious_ratio > self.thresholds.max_suspicious_ratio:
            reasons.append("high_suspicious_ratio")
        if phrase_hits > 0:
            reasons.append("artifact_phrase_detected")
        if identifier_hits > 0:
            reasons.append("bibliographic_identifier_detected")
        if identifier_hits >= 3:
            reasons.append("high_identifier_density")
        if any(pattern.search(text) for pattern in self.boilerplate_patterns):
            reasons.append("boilerplate_detected")

        score = 1.0
        score -= max(0.0, (self.thresholds.min_alpha_ratio - alpha_ratio) * 1.5)
        score -= max(0.0, suspicious_ratio * 2.0)
        score -= min(0.35, phrase_hits * 0.08)
        score -= min(0.30, identifier_hits * 0.10)
        score -= max(0.0, (0.25 - unique_ratio) * 1.2)
        score = float(np.clip(score, 0.0, 1.0))

        if {"too_few_tokens", "low_alpha_ratio", "high_suspicious_ratio", "boilerplate_detected"}.intersection(reasons):
            label = "drop"
        elif score < self.thresholds.low_quality_score:
            label = "low_quality"
        else:
            label = "keep"

        reason_text = "|".join(reasons) if reasons else "ok"
        return label, score, reason_text

    def clean_series(self, text_series: pd.Series) -> pd.DataFrame:
        cleaned = text_series.fillna("").astype(str).map(self.clean_text)

        labels = []
        scores = []
        reasons = []
        for text in cleaned:
            label, score, reason = self._score_text(text)
            labels.append(label)
            scores.append(score)
            reasons.append(reason)

        return pd.DataFrame(
            {
                "clean_text": cleaned,
                "doc_quality_label": labels,
                "doc_quality_score": scores,
                "doc_quality_reasons": reasons,
            },
            index=text_series.index,
        )
