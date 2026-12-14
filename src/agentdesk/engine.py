"""Motor: liga cadencia, politica, LLM, canal e CRM.

Fluxo completo, e a unica sequencia que existe:

    plan()    -> que marcos venceram e quem pode receber
    draft()   -> o LLM escreve, o linter aprova ou manda repetir
    approve() -> o humano (ou a regra) libera
    send()    -> o canal entrega, o store grava, o CRM fica com a nota
"""

from __future__ import annotations

import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from .cadence import milestones_for
from .config import Config
from .llm.base import ComposeRequest, LLMProvider
from .models import (
    Contact,
    Decision,
    Draft,
    DraftStatus,
    InboundMessage,
    Milestone,
    Purchase,
    SendResult,
)
from .policy import Policy, local_time
from .store import Store
from .style import Violation, lint

OPT_OUT_WORDS = (
    "sair",
    "parar",
    "cancelar",
    "descadastrar",
    "nao quero mais",
    "não quero mais",
    "stop",
)


@dataclass(frozen=True, slots=True)
class PlanItem:
    contact: Contact
    milestone: Milestone
    decision: Decision
    purchase: Purchase | None = None


@dataclass(frozen=True, slots=True)
class RunResult:
    """Resultado de uma volta completa: bloqueado, rascunho ou envio."""

    item: PlanItem
    draft: Draft | None = None
    result: SendResult | None = None

    @property
    def estado(self) -> str:
        if self.draft is None:
            return f"bloqueado: {self.item.decision.reason}"
        if self.result is None:
            return f"rascunho {self.draft.id} aguarda aprovacao"
        if self.result.ok:
            return f"enviado ({self.result.provider_id})"
        return f"nao enviado: {self.result.error}"


class Engine:
    def __init__(
        self,
        config: Config,
        *,
        crm,
        channel,
        llm: LLMProvider,
        store: Store,
        policy: Policy | None = None,
        composer_retries: int = 1,
        clock: Callable[[], datetime] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.config = config
        self.crm = crm
        self.channel = channel
        self.llm = llm
        self.store = store
        self.policy = policy or Policy(config.business)
        self.composer_retries = composer_retries
        self._clock = clock or (lambda: datetime.now(tz=UTC))
        self._rng = rng or random.Random()

    # -- tempo -------------------------------------------------------------
    def now(self) -> datetime:
        return self._clock()

    def today(self) -> date:
        return local_time(self.now(), self.config.business.timezone).date()

    # -- 1. plano ----------------------------------------------------------
    def plan(
        self,
        today: date | None = None,
        limit: int | None = None,
        contact_limit: int | None = None,
    ) -> list[PlanItem]:
        dia = today or self.today()
        agora = self.now()
        plano: list[PlanItem] = []

        for contact in self.crm.list_contacts(limit=contact_limit):
            if limit is not None and len(plano) >= limit:
                break
            try:
                purchases = self.crm.purchases_for(contact.id)
            except Exception as exc:  # noqa: BLE001 - um cliente nao derruba o plano
                self.store.record_event(
                    contact.id, "crm_error", agora, {"erro": str(exc)}
                )
                continue
            if not purchases:
                continue

            ultimo_contacto = self.store.last_contact_at(contact.id)
            marcos = milestones_for(
                contact,
                purchases,
                self.config.rules,
                dia,
                first_contact_done=ultimo_contacto is not None,
            )
            for marco in marcos:
                if self.store.already_sent(marco.key):
                    continue
                decisao = self.decide(contact, marco)
                plano.append(
                    PlanItem(
                        contact=contact,
                        milestone=marco,
                        decision=decisao,
                        purchase=self._purchase_for(purchases, marco),
                    )
                )
        return plano

    def decide(self, contact: Contact, milestone: Milestone | None = None) -> Decision:
        agora = self.now()
        if self.store.has_event(contact.id, "escalation"):
            return Decision(False, "cliente sinalizou reclamacao: precisa de humano")
        inbound = self.store.last_inbound_at(contact.id)
        thread_active = False
        if inbound is not None:
            limite = agora - timedelta(hours=self.config.business.thread_active_hours)
            thread_active = inbound >= limite
        mes_actual = local_time(agora, self.config.business.timezone)
        return self.policy.check(
            contact=contact,
            milestone=milestone,
            now=agora,
            last_contact_at=self.store.last_contact_at(contact.id),
            thread_active=thread_active,
            store_contact_at=self.crm.last_store_contact_at(contact.id),
            sent_this_month=self.store.sent_this_month(
                contact.id, mes_actual.year, mes_actual.month
            ),
        )

    # -- 2. rascunho -------------------------------------------------------
    def draft(self, item: PlanItem) -> Draft:
        contacto = item.contact
        primeiro_contacto = self.store.last_contact_at(contacto.id) is None
        produto = item.purchase.product if item.purchase else ""
        pedido = ComposeRequest(
            contact_name=contacto.name,
            kind=item.milestone.kind,
            label=item.milestone.label,
            language=self.config.voice.language,
            voice=self.config.voice,
            is_first_contact=primeiro_contacto,
            context={
                "loja": item.purchase.store if item.purchase else self.config.tenant_name,
                "produto": produto,
                "venda": item.purchase.sold_on.isoformat() if item.purchase else "",
                "marco": item.milestone.due_on.isoformat(),
            },
            playbook=self.config.playbook,
        )

        problemas: list[Violation] = []
        bolhas: list[str] = []
        for _ in range(self.composer_retries + 1):
            bolhas = self.llm.compose(pedido)
            problemas = lint(
                bolhas,
                self.config.voice,
                is_first_contact=primeiro_contacto,
                product=produto,
            )
            if not problemas:
                break
            pedido = replace(pedido, feedback=tuple(str(p) for p in problemas))

        notas = [str(p) for p in problemas]
        estado = DraftStatus.PENDING
        if not problemas and self.config.autonomy.mode == "auto":
            amostra = self.config.autonomy.review_rate
            if amostra and self._rng.random() < amostra:
                notas.append("amostra para revisao humana (autonomy.review_rate)")
            else:
                estado = DraftStatus.APPROVED
                notas.append("aprovado automaticamente (autonomy.mode=auto)")

        draft = Draft(
            id=uuid.uuid4().hex[:12],
            contact_id=contacto.id,
            milestone_key=item.milestone.key,
            kind=item.milestone.kind,
            bubbles=bolhas,
            status=estado,
            created_at=self.now(),
            notes=notas,
        )
        self.store.save_draft(draft)
        self.store.record_event(
            contacto.id,
            "draft",
            self.now(),
            {
                "draft_id": draft.id,
                "kind": draft.kind,
                "violacoes": [str(p) for p in problemas],
                "estado": estado.value,
            },
        )
        if estado is DraftStatus.APPROVED:
            self.store.record_event(
                contacto.id, "auto_approved", self.now(), {"draft_id": draft.id}
            )
        return draft

    # -- 3. aprovacao ------------------------------------------------------
    def approve(self, draft_id: str) -> Draft:
        draft = self.store.get_draft(draft_id)
        if draft.status is not DraftStatus.PENDING:
            raise ValueError(f"rascunho {draft_id} nao esta pendente ({draft.status.value})")
        draft.status = DraftStatus.APPROVED
        self.store.update_draft(draft)
        self.store.record_event(
            draft.contact_id, "approved", self.now(), {"draft_id": draft.id}
        )
        return draft

    def reject(self, draft_id: str, reason: str = "") -> Draft:
        draft = self.store.get_draft(draft_id)
        if draft.status is DraftStatus.SENT:
            raise ValueError("nao se cancela um rascunho ja enviado")
        draft.status = DraftStatus.SKIPPED
        if reason:
            draft.notes.append(reason)
        self.store.update_draft(draft)
        self.store.record_event(
            draft.contact_id, "rejected", self.now(), {"draft_id": draft.id, "motivo": reason}
        )
        return draft

    # -- 4. envio ----------------------------------------------------------
    def send(self, draft_id: str) -> SendResult:
        draft = self.store.get_draft(draft_id)
        agora = self.now()

        if draft.status is DraftStatus.SENT:
            return SendResult(ok=False, error="rascunho ja enviado")
        if draft.status is not DraftStatus.APPROVED:
            if draft.status is DraftStatus.PENDING:
                return SendResult(
                    ok=False,
                    error=(
                        "rascunho precisa de aprovacao antes do envio "
                        f"(autonomy.mode={self.config.autonomy.mode})"
                    ),
                )
            return SendResult(ok=False, error=f"rascunho nao esta aprovado ({draft.status.value})")
        if self.store.already_sent(draft.milestone_key):
            return SendResult(ok=False, error="este marco ja foi enviado a este cliente")

        if self.config.autonomy.mode == "auto":
            limite = self.config.autonomy.max_messages_per_day
            if self.store.sent_count_on(self.today()) >= limite:
                return SendResult(
                    ok=False,
                    error=(
                        f"limite diario de {limite} "
                        f"{'mensagem' if limite == 1 else 'mensagens'} atingido "
                        "(autonomy.max_messages_per_day)"
                    ),
                )

        contact = self.crm.get_contact(draft.contact_id)
        decisao = self.decide(contact)
        if not decisao.allowed:
            return SendResult(ok=False, error=str(decisao))

        ids: list[str | None] = []
        for indice, bolha in enumerate(draft.bubbles):
            resultado = self.channel.send_text(contact.phone, bolha)
            if not resultado.ok:
                draft.status = DraftStatus.FAILED
                draft.notes.append(f"falha na bolha {indice + 1}: {resultado.error}")
                self.store.update_draft(draft)
                self.store.record_event(
                    contact.id,
                    "send_failed",
                    agora,
                    {"draft_id": draft.id, "bolha": indice + 1, "erro": resultado.error},
                )
                return resultado
            ids.append(resultado.provider_id)

        draft.status = DraftStatus.SENT
        self.store.update_draft(draft)
        self.store.mark_sent(draft, at=agora, provider_id=ids[-1] if ids else None)
        self.crm.log_sent(
            contact=contact,
            milestone=self._milestone_of(draft),
            draft=draft,
            at=agora,
        )
        self.store.record_event(
            contact.id,
            "sent",
            agora,
            {"draft_id": draft.id, "provider_id": ids[-1] if ids else None},
        )
        return SendResult(ok=True, provider_id=ids[-1] if ids else None)

    # -- 5. uma volta completa ---------------------------------------------
    def run(
        self,
        today: date | None = None,
        limit: int | None = None,
        contact_limit: int | None = None,
    ) -> list[RunResult]:
        """Planear, escrever e (em modo auto) enviar. O que um cron chama.

        Em `approval`, para nos rascunhos: nada sai daqui sem alguem aprovar.
        Em `auto`, envia o que passou no linter e respeita o limite diario.
        """
        resultados: list[RunResult] = []
        for item in self.plan(today, limit=limit, contact_limit=contact_limit):
            if limit is not None and len(resultados) >= limit:
                break
            if not item.decision.allowed:
                resultados.append(RunResult(item))
                continue
            draft = self.draft(item)
            if draft.status is not DraftStatus.APPROVED:
                resultados.append(RunResult(item, draft))
                continue
            resultados.append(RunResult(item, draft, self.send(draft.id)))
        return resultados

    # -- 6. entrada --------------------------------------------------------
    def handle_inbound(self, message: InboundMessage) -> str:
        """Registra a resposta do cliente, trata opt-out e sinaliza reclamacao.

        Devolve 'desconhecido', 'registado', 'opt_out' ou 'escalar'.
        """
        contact = self.crm.find_by_phone(message.contact_phone)
        if contact is None:
            return "desconhecido"

        self.store.record_event(
            contact.id,
            "inbound",
            message.received_at,
            {"text": message.text, "provider_id": message.provider_id},
        )

        texto = message.text.strip().lower()
        if any(palavra in texto for palavra in OPT_OUT_WORDS):
            self.crm.mark_opt_out(contact.id)
            self.store.record_event(contact.id, "opt_out", message.received_at, {"text": texto})
            return "opt_out"

        # Em modo autonomo, uma reclamacao tem de parar o agente naquele cliente.
        if any(palavra in texto for palavra in self.config.autonomy.escalate_keywords):
            self.store.record_event(
                contact.id, "escalation", message.received_at, {"text": texto}
            )
            return "escalar"
        return "registado"

    # -- auxiliares --------------------------------------------------------
    @staticmethod
    def _purchase_for(purchases: list[Purchase], milestone: Milestone) -> Purchase | None:
        anteriores = [p for p in purchases if p.sold_on <= milestone.due_on]
        if anteriores:
            return max(anteriores, key=lambda p: p.sold_on)
        return min(purchases, key=lambda p: p.sold_on) if purchases else None

    @staticmethod
    def _milestone_of(draft: Draft) -> Milestone:
        partes = draft.milestone_key.split(":")
        due = date.fromisoformat(partes[-1]) if len(partes) >= 3 else date.today()
        kind = partes[1] if len(partes) > 1 else draft.kind
        return Milestone(contact_id=draft.contact_id, kind=kind, due_on=due)
