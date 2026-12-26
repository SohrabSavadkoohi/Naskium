"""Settings Tab for Naskium with Multi-Provider AI Account Setup & Auto-Failover.

Requirements 10 & 11:
- Configures Groq, Claude, ChatGPT, Gemini, DeepSeek, Qwen, Kimi, Ollama, LM Studio.
- Monolingual language and theme selectors.
- Monolingual AI provider cards (labels, placeholders, buttons).
- Working test connection button with explicit success/error feedback.
- All labels have mouse-selectable text flags.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout,
                             QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

from .. import ocr_check, secrets, settings
from ..ai.ai_manager import PROVIDER_CONFIGS, call_single_provider, sanitize_model
from ..i18n import get_lang, set_lang, t
from . import theme


class ProviderConfigCard(QGroupBox):
    """Configuration box for an individual AI provider."""

    def __init__(self, provider_key: str, parent=None):
        cfg = PROVIDER_CONFIGS.get(provider_key, {})
        super().__init__(f" {cfg.get('name', provider_key)}", parent)
        self.provider_key = provider_key
        self.cfg = cfg
        self._init_ui()
        self.load()
        self.retranslate_ui()

    def _init_ui(self):
        self.form = QFormLayout(self)
        self.form.setContentsMargins(8, 8, 8, 8)
        self.form.setSpacing(6)

        self.chk_enabled = QCheckBox(t("chk_enabled_failover"))
        self.form.addRow(self.chk_enabled)

        self.lbl_model = QLabel(t("lbl_model_name"))
        self.lbl_model.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.model_in = QLineEdit()
        self.model_in.setPlaceholderText(self.cfg.get("default_model", ""))
        self.form.addRow(self.lbl_model, self.model_in)

        self.lbl_key = QLabel(t("lbl_api_key"))
        self.lbl_key.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.key_in = QLineEdit()
        self.key_in.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow(self.lbl_key, self.key_in)

        if self.cfg.get("type") == "openai_compat":
            self.lbl_url = QLabel(t("lbl_server_endpoint"))
            self.lbl_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.url_in = QLineEdit()
            self.url_in.setText(self.cfg.get("url", ""))
            self.form.addRow(self.lbl_url, self.url_in)
        else:
            self.lbl_url = None
            self.url_in = None

        btn_row = QHBoxLayout()
        self.btn_save = QPushButton(t("btn_save"))
        self.btn_save.clicked.connect(self.save)
        btn_row.addWidget(self.btn_save)

        self.btn_test = QPushButton(t("btn_test_conn"))
        self.btn_test.clicked.connect(self.test)
        btn_row.addWidget(self.btn_test)
        btn_row.addStretch(1)
        self.form.addRow(btn_row)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet("font-size: 11px;")
        self.lbl_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.form.addRow(self.lbl_status)

    def retranslate_ui(self):
        """Monolingual updates (Requirement 10)."""
        self.chk_enabled.setText(t("chk_enabled_failover"))
        self.lbl_model.setText(t("lbl_model_name"))
        self.lbl_key.setText(t("lbl_api_key"))
        if self.lbl_url:
            self.lbl_url.setText(t("lbl_server_endpoint"))

        if self.provider_key in ("ollama", "lmstudio"):
            self.key_in.setPlaceholderText(t("ph_local_no_key"))
        else:
            self.key_in.setPlaceholderText(t("ph_api_key"))

        self.btn_save.setText(t("btn_save"))
        self.btn_test.setText(t("btn_test_conn"))

    def load(self):
        all_settings = settings.load()
        # Requirement 6: ONLY the default provider (Gemini) enabled by default; all others unchecked
        enabled_list = all_settings.get("enabled_providers")
        if enabled_list is None:
            enabled_list = ["gemini"]
        self.chk_enabled.setChecked(self.provider_key in enabled_list)

        saved_models = all_settings.get("provider_models") or {}
        self.model_in.setText(saved_models.get(self.provider_key, self.cfg.get("default_model", "")))

        if secrets.has_key(self.provider_key):
            self.key_in.setText("••••••••••")

    def _persist_data(self):
        all_settings = settings.load()
        enabled_list = set(all_settings.get("enabled_providers") or ["gemini"])
        if self.chk_enabled.isChecked():
            enabled_list.add(self.provider_key)
        else:
            enabled_list.discard(self.provider_key)
        all_settings["enabled_providers"] = list(enabled_list)

        saved_models = all_settings.get("provider_models") or {}
        model_name = self.model_in.text().strip() or self.cfg.get("default_model", "")
        saved_models[self.provider_key] = sanitize_model(self.provider_key, model_name)
        all_settings["provider_models"] = saved_models

        settings.save(all_settings)

        key_text = self.key_in.text().strip()
        if key_text and key_text != "••••••••••":
            ok, msg = secrets.store_key(self.provider_key, key_text)
            if ok:
                self.key_in.setText("••••••••••")
            return ok, msg
        return True, t("status_saved_ok")

    def save(self):
        ok, msg = self._persist_data()
        self.lbl_status.setText(msg)
        self.lbl_status.setStyleSheet("color: #10b981;" if ok else "color: #ef4444;")

    def test(self):
        """Test connection with clear success/error feedback (Requirement 11)."""
        self.lbl_status.setText(t("status_testing"))
        self.lbl_status.setStyleSheet("color: #60a5fa;")
        QApplication.processEvents()

        key = secrets.load_key(self.provider_key) if self.key_in.text() == "••••••••••" else self.key_in.text().strip()
        raw_model = self.model_in.text().strip() or self.cfg.get("default_model")
        mdl = sanitize_model(self.provider_key, raw_model)

        try:
            res = call_single_provider(
                self.provider_key,
                "You are a test ping bot. Respond only 'OK'.",
                "Ping",
                custom_model=mdl,
                api_key_override=key,
            )
            success_str = f" {t('status_test_success')} ({mdl}): {res[:30].strip()}"
            self.lbl_status.setText(success_str)
            self.lbl_status.setStyleSheet("color: #10b981; font-weight: bold;")

            # Quietly persist without overwriting lbl_status
            self._persist_data()

            QMessageBox.information(
                self, t("btn_test_conn"),
                f"{t('status_test_success')}!\n\nProvider: {self.cfg.get('name', self.provider_key)}\nModel: {mdl}\nResponse: {res.strip()}"
            )
        except Exception as e:
            err_str = f" {t('status_test_failed')}: {e}"
            self.lbl_status.setText(err_str)
            self.lbl_status.setStyleSheet("color: #ef4444; font-weight: bold;")
            QMessageBox.warning(
                self, t("btn_test_conn"),
                f"{t('status_test_failed')}:\n\n{e}"
            )


class SettingsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.provider_cards: list = []
        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        container = QWidget()
        c_layout = QVBoxLayout(container)
        c_layout.setSpacing(10)

        # ── 1. General & Appearance ──
        self.grp_gen = QGroupBox(t("grp_appearance"))
        f_gen = QFormLayout(self.grp_gen)

        self.lbl_lang = QLabel(t("lbl_language"))
        self.lbl_lang.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lang_combo = QComboBox()
        self._populate_lang_combo()
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        f_gen.addRow(self.lbl_lang, self.lang_combo)

        self.lbl_theme = QLabel(t("lbl_theme"))
        self.lbl_theme.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.theme_combo = QComboBox()
        self._populate_theme_combo()
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        f_gen.addRow(self.lbl_theme, self.theme_combo)

        c_layout.addWidget(self.grp_gen)

        # ── 2. Multi-Provider AI Accounts & Failover ──
        self.grp_ai = QGroupBox(t("grp_ai_accounts"))
        f_ai = QVBoxLayout(self.grp_ai)

        primary_row = QHBoxLayout()
        self.lbl_primary_prov = QLabel(t("lbl_primary_prov"))
        self.lbl_primary_prov.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.primary_prov_combo = QComboBox()
        self.primary_prov_combo.addItem("Google Gemini", "gemini")
        self.primary_prov_combo.addItem("Groq", "groq")
        self.primary_prov_combo.addItem("DeepSeek", "deepseek")
        self.primary_prov_combo.addItem("Anthropic Claude", "claude")
        self.primary_prov_combo.addItem("OpenAI ChatGPT", "chatgpt")
        self.primary_prov_combo.addItem("Alibaba Qwen", "qwen")
        self.primary_prov_combo.addItem("Moonshot Kimi", "kimi")
        self.primary_prov_combo.addItem("Ollama (Local)", "ollama")
        self.primary_prov_combo.addItem("LM Studio (Local)", "lmstudio")
        self.primary_prov_combo.currentIndexChanged.connect(self._on_primary_changed)
        primary_row.addWidget(self.lbl_primary_prov)
        primary_row.addWidget(self.primary_prov_combo)
        primary_row.addStretch(1)
        f_ai.addLayout(primary_row)

        self.chk_failover = QCheckBox(t("chk_failover"))
        self.chk_failover.setChecked(True)
        self.chk_failover.toggled.connect(self._toggle_failover)
        f_ai.addWidget(self.chk_failover)

        self.lbl_desc = QLabel(t("lbl_ai_desc"))
        self.lbl_desc.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.lbl_desc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        f_ai.addWidget(self.lbl_desc)

        providers = ["gemini", "groq", "deepseek", "claude", "chatgpt", "qwen", "kimi", "ollama", "lmstudio"]
        for p in providers:
            card = ProviderConfigCard(p, self)
            self.provider_cards.append(card)
            f_ai.addWidget(card)

        c_layout.addWidget(self.grp_ai)

        scroll.setWidget(container)
        v.addWidget(scroll)

        self._load_active_provider()

    def _populate_lang_combo(self):
        cur_code = self.lang_combo.currentData() or get_lang()
        self.lang_combo.blockSignals(True)
        self.lang_combo.clear()

        lang = get_lang()
        if lang == "en":
            self.lang_combo.addItem("Persian", "fa")
            self.lang_combo.addItem("English", "en")
            self.lang_combo.addItem("Arabic", "ar")
        elif lang == "ar":
            self.lang_combo.addItem("الفارسية", "fa")
            self.lang_combo.addItem("الإنكليزية", "en")
            self.lang_combo.addItem("العربية", "ar")
        else:
            self.lang_combo.addItem("فارسی", "fa")
            self.lang_combo.addItem("انگلیسی", "en")
            self.lang_combo.addItem("عربی", "ar")

        idx = self.lang_combo.findData(cur_code)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.blockSignals(False)

    def _populate_theme_combo(self):
        cur_theme = self.theme_combo.currentData()
        if not cur_theme:
            from .. import settings as _settings
            cur_theme = _settings.load().get("theme") or "black_amoled"
        if cur_theme == "navy":
            cur_theme = "persian_blue"
        if cur_theme == "dark":
            cur_theme = "black_amoled"
        self.theme_combo.blockSignals(True)
        self.theme_combo.clear()

        theme_keys = [
            ("theme_black_amoled", "black_amoled"),
            ("theme_light", "light"),
            ("theme_navy", "persian_blue"),
            ("theme_sepia", "sepia"),
        ]

        for k, val in theme_keys:
            self.theme_combo.addItem(t(k), val)

        idx = self.theme_combo.findData(cur_theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.theme_combo.blockSignals(False)

    def _load_active_provider(self):
        s = settings.load()
        p = s.get("provider", "gemini")
        idx = self.primary_prov_combo.findData(p)
        if idx >= 0:
            self.primary_prov_combo.setCurrentIndex(idx)

    def _on_primary_changed(self, idx):
        p = self.primary_prov_combo.currentData()
        if p:
            s = settings.load()
            s["provider"] = p
            cur_model = s.get("model")
            s["model"] = sanitize_model(p, cur_model)
            settings.save(s)

    def _on_lang_changed(self, idx):
        code = self.lang_combo.currentData()
        if code and code != get_lang():
            set_lang(code)
            all_s = settings.load()
            all_s["lang"] = code
            settings.save(all_s)
            mw = self.window()
            if hasattr(mw, "retranslate_all"):
                mw.retranslate_all()

    def _on_theme_changed(self, idx):
        th_key = self.theme_combo.currentData()
        if th_key:
            all_s = settings.load()
            all_s["theme"] = th_key
            settings.save(all_s)
            mw = self.window()
            if hasattr(mw, "apply_theme"):
                mw.apply_theme(th_key)
            else:
                app = QApplication.instance()
                if app:
                    app.setStyleSheet(theme.qss(th_key))

    def _toggle_failover(self, checked: bool):
        all_s = settings.load()
        all_s["ai_failover_enabled"] = checked
        settings.save(all_s)

    def retranslate_ui(self):
        """Strictly monolingual retranslation (Requirement 10)."""
        self.grp_gen.setTitle(t("grp_appearance"))
        self.lbl_lang.setText(t("lbl_language"))
        self.lbl_theme.setText(t("lbl_theme"))
        self.grp_ai.setTitle(t("grp_ai_accounts"))
        self.lbl_primary_prov.setText(t("lbl_primary_prov"))
        self.chk_failover.setText(t("chk_failover"))
        self.lbl_desc.setText(t("lbl_ai_desc"))

        self._populate_lang_combo()
        self._populate_theme_combo()

        for card in self.provider_cards:
            card.retranslate_ui()
