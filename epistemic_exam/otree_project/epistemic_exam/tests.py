"""Боты для команды `otree test epistemic_exam`.

Три типа поведения проходят весь эксперимент, и бот проверяет начисление очков
по каждому вопросу и итоговую выплату. Первый бот также проверяет отклонение
неверных контрольных вопросов и истечение времени на вопрос.
"""
import random

from otree.api import Bot, Submission, SubmissionMustFail, expect

from . import (
    C,
    Comprehension,
    Intro,
    Question,
    ReviewBlock3,
    Survey,
    logic,
)

RIGHT_ANSWERS = dict(comp_1=84, comp_2=-156, comp_3=70, comp_4=50, comp_5=0, comp_6=0)
# Вероятность верного ответа по типам вопросов.
ACCURACY = dict(easy=0.85, hard=0.6, trick=0.35)
# Базовая уверенность по типам вопросов для трёх типов поведения.
STYLES = (
    dict(easy=85, hard=60, trick=50),  # хорошо откалиброванный
    dict(easy=90, hard=75, trick=80),  # самоуверенный
    dict(easy=70, hard=50, trick=50),  # осторожный
)


class PlayerBot(Bot):
    def play_round(self):
        bot_number = self.player.id_in_subsession
        style = STYLES[(bot_number - 1) % len(STYLES)]

        if self.round_number == 1:
            yield Intro
            wrong = dict(RIGHT_ANSWERS, comp_2=156)
            yield SubmissionMustFail(Comprehension, wrong)
            expect(self.player.comp_errors, 1)
            yield Comprehension, RIGHT_ANSWERS

        # Первый бот один раз не успевает ответить на первый вопрос второго блока.
        if bot_number == 1 and self.round_number == C.QUESTIONS_PER_BLOCK + 1:
            yield Submission(Question, {}, timeout_happened=True, check_html=False)
            expect(self.player.answered, 0)
            expect(self.player.raw_score, 0)
        else:
            yield SubmissionMustFail(Question, dict(rt_ms=1000, blur_count=0))
            is_right = random.random() < ACCURACY[self.player.difficulty]
            correct_option = self.player.correct_option
            confidence = style[self.player.difficulty]
            yield Question, dict(
                choice=correct_option + 1 if is_right else 2 - correct_option,
                confidence=confidence,
                rt_ms=random.randint(2000, 20000),
                blur_count=0,
            )
            expect(self.player.answered, 1)
            expect(self.player.is_correct, int(is_right))
            expect(self.player.raw_score, logic.score(confidence, is_right))

        if self.round_number == C.NUM_ROUNDS:
            yield SubmissionMustFail(ReviewBlock3, dict(withdrawal_selection='1,1,2'))
            yield SubmissionMustFail(ReviewBlock3, dict(withdrawal_selection='1,2'))
            yield SubmissionMustFail(ReviewBlock3, dict(withdrawal_selection='1,2,13'))
            yield ReviewBlock3, dict(withdrawal_selection='1,2,3')
            for row in self.player.in_rounds(25, 36):
                expect(row.is_withdrawn, row.position <= 3)
                expect(row.final_score, 0 if row.position <= 3 else row.raw_score)
            yield Survey, dict(used_help=0)
            rounds = self.player.in_all_rounds()
            total = C.ENDOWMENT + sum(p.final_score for p in rounds)
            expect(self.player.total_points, max(0, total))
            expect(self.player.payoff, max(0, total))
