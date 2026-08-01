import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    AnswerScoreStatus, AttemptAnswer, AttemptEvaluation, AttemptQuestion,
    AttemptQuestionOption, AttemptQuestionScore, AttemptStatus, EvaluationStatus,
    Exam, ExamAssignment, ExamAttempt, ExamSection, ExamVersion, QuestionVersion,
    ResultPublication, ResultRank, StudentProfile, Subject, Topic, User,
)
from app.services.audit import add_audit

FINAL_ATTEMPTS = {AttemptStatus.SUBMITTED, AttemptStatus.AUTO_SUBMITTED}
D = lambda value: Decimal(str(value or 0))
Q = lambda value: D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)

async def evaluate_attempt(db: AsyncSession, attempt: ExamAttempt, source: str, actor: User | None = None, reason: str | None = None, force_new: bool = False):
    attempt = await db.scalar(select(ExamAttempt).where(ExamAttempt.id == attempt.id).with_for_update())
    if attempt.status not in FINAL_ATTEMPTS:
        raise HTTPException(409, "Only submitted attempts can be evaluated")
    prior = await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id == attempt.id).order_by(AttemptEvaluation.evaluation_version.desc()).with_for_update())
    if prior and not force_new:
        return prior
    version = await db.get(ExamVersion, attempt.exam_version_id)
    questions = (await db.scalars(select(AttemptQuestion).where(AttemptQuestion.attempt_id == attempt.id).order_by(AttemptQuestion.sequence_number))).all()
    answers = (await db.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))).all()
    answer_map = {a.attempt_question_id: a for a in answers}
    checksum_source = {"attempt": attempt.public_id, "version": (prior.evaluation_version + 1 if prior else 1), "answers": [(q.public_id, (answer_map.get(q.id).selected_option_ids if answer_map.get(q.id) else [])) for q in questions], "rules": {"mode": version.multiple_correct_mode, "formula": version.partial_scoring_formula, "pass": str(version.pass_percentage)}}
    checksum = hashlib.sha256(json.dumps(checksum_source, sort_keys=True).encode()).hexdigest()
    evaluation = AttemptEvaluation(attempt_id=attempt.id, evaluation_version=prior.evaluation_version + 1 if prior else 1, status=EvaluationStatus.EVALUATING, evaluation_source=source, evaluated_by=actor.id if actor else None, reason=reason, checksum=checksum)
    db.add(evaluation); await db.flush();add_audit(db, "evaluation_started", "attempt_evaluation", evaluation.public_id, actor, new_values={"attempt":attempt.public_id,"evaluation_version":evaluation.evaluation_version,"source":source})
    counts = defaultdict(int); total_marks = marks_obtained = negative_total = Decimal("0")
    for question in questions:
        qversion = await db.get(QuestionVersion, question.question_version_id)
        answer = answer_map.get(question.id)
        selected_attempt_ids = list(answer.selected_option_ids if answer else [])
        options = (await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id == question.id))).all()
        option_map = {item.public_id: item.question_option_version_id for item in options}
        selected = [option_map[item] for item in selected_attempt_ids if item in option_map]
        correct = list(qversion.correct_answer_snapshot or [])
        maximum, negative = D(question.marks), D(question.negative_marks)
        awarded = positive = negative_applied = Decimal("0")
        if not selected:
            status, scoring_reason = AnswerScoreStatus.UNANSWERED, "No response submitted; zero marks awarded."
        elif qversion.question_snapshot.get("question_type") != "multiple_correct":
            if set(selected) == set(correct):
                status, positive, awarded, scoring_reason = AnswerScoreStatus.CORRECT, maximum, maximum, "Correct single response; full marks awarded."
            else:
                status, negative_applied, awarded, scoring_reason = AnswerScoreStatus.INCORRECT, negative, -negative, "Incorrect response; configured negative marks applied."
        elif (version.multiple_correct_mode or "exact_match") == "exact_match":
            if set(selected) == set(correct):
                status, positive, awarded, scoring_reason = AnswerScoreStatus.CORRECT, maximum, maximum, "All and only correct options selected; full marks awarded."
            elif set(selected) - set(correct):
                status, negative_applied, awarded, scoring_reason = AnswerScoreStatus.INCORRECT, negative, -negative, "An incorrect option was selected; configured negative marks applied."
            else:
                status, scoring_reason = AnswerScoreStatus.INCORRECT, "Exact match required; response was incomplete."
        else:
            correct_selected = len(set(selected) & set(correct))
            incorrect_selected = len(set(selected) - set(correct))
            incorrect_available = max(1, len(options) - len(correct))
            formula=version.partial_scoring_formula or {"correct_fraction":"equal","incorrect_fraction":"equal","minimum":"negative_marks"};correct_rule=formula.get("correct_fraction","equal");incorrect_rule=formula.get("incorrect_fraction","equal");minimum_rule=formula.get("minimum","negative_marks")
            correct_unit=maximum/D(max(1,len(correct))) if correct_rule=="equal" else maximum*D(correct_rule);incorrect_unit=negative/D(incorrect_available) if incorrect_rule=="equal" else negative*D(incorrect_rule);floor=-negative if minimum_rule=="negative_marks" else Decimal("0") if minimum_rule=="zero" else D(minimum_rule)
            positive = correct_unit * D(correct_selected)
            deduction = incorrect_unit * D(incorrect_selected)
            awarded = max(floor, min(maximum, positive - deduction))
            negative_applied = min(negative, deduction)
            if set(selected) == set(correct): status = AnswerScoreStatus.CORRECT
            elif awarded > 0: status = AnswerScoreStatus.PARTIALLY_CORRECT
            else: status = AnswerScoreStatus.INCORRECT
            scoring_reason = f"Configured partial formula {formula}: {correct_selected}/{len(correct)} correct selections; {incorrect_selected} incorrect selections; floor {floor}."
        counts[status.value] += 1; total_marks += maximum; marks_obtained += awarded; negative_total += negative_applied
        db.add(AttemptQuestionScore(evaluation_id=evaluation.id, attempt_question_id=question.id, response_snapshot=selected, correct_answer_snapshot=correct, answer_status=status, maximum_marks=Q(maximum), positive_marks=Q(positive), negative_marks=Q(negative_applied), marks_awarded=Q(awarded), scoring_reason=scoring_reason))
    percentage = (marks_obtained / total_marks * 100) if total_marks else Decimal("0")
    evaluation.total_questions=len(questions); evaluation.answered_questions=len(questions)-counts["unanswered"]; evaluation.unanswered_questions=counts["unanswered"]; evaluation.correct_questions=counts["correct"]; evaluation.incorrect_questions=counts["incorrect"]; evaluation.partially_correct_questions=counts["partially_correct"]; evaluation.total_marks=Q(total_marks); evaluation.marks_obtained=Q(marks_obtained); evaluation.negative_marks=Q(negative_total); evaluation.percentage=Q(percentage); evaluation.pass_status="passed" if percentage >= D(version.pass_percentage) else "failed"; evaluation.status=EvaluationStatus.EVALUATED; evaluation.evaluated_at=utcnow()
    add_audit(db, "re_evaluation_completed" if force_new else "evaluation_completed", "attempt_evaluation", evaluation.public_id, actor, new_values={"attempt":attempt.public_id,"evaluation_version":evaluation.evaluation_version,"score":str(evaluation.marks_obtained),"checksum":checksum})
    await db.commit()
    return evaluation

async def ensure_evaluated(db: AsyncSession, attempt: ExamAttempt, source: str):
    try:
        return await evaluate_attempt(db, attempt, source)
    except HTTPException:
        return None

async def generate_ranks(db: AsyncSession, version: ExamVersion, actor: User | None = None):
    if not version.provisional_ranking:
        assigned=await db.scalar(select(func.count(ExamAssignment.id)).where(ExamAssignment.exam_version_id==version.id)) or 0
        finalized=await db.scalar(select(func.count(func.distinct(ExamAttempt.assignment_id))).where(ExamAttempt.exam_version_id==version.id,ExamAttempt.status.in_(list(FINAL_ATTEMPTS)))) or 0
        unfinished=await db.scalar(select(func.count(ExamAttempt.id)).where(ExamAttempt.exam_version_id==version.id,ExamAttempt.status.notin_(list(FINAL_ATTEMPTS|{AttemptStatus.CANCELLED,AttemptStatus.INVALIDATED})))) or 0
        if unfinished or (utcnow()<version.available_until and finalized<assigned):raise HTTPException(409,"Final ranking requires every required attempt to be finalized")
    evaluations = (await db.scalars(select(AttemptEvaluation).join(ExamAttempt, ExamAttempt.id == AttemptEvaluation.attempt_id).where(ExamAttempt.exam_version_id == version.id, AttemptEvaluation.status.in_([EvaluationStatus.EVALUATED, EvaluationStatus.PUBLISHED])))).all()
    # Keep only the latest immutable evaluation for each attempt.
    latest = {}
    for item in evaluations:
        if item.attempt_id not in latest or item.evaluation_version > latest[item.attempt_id].evaluation_version: latest[item.attempt_id] = item
    rows=[]
    for evaluation in latest.values():
        attempt=await db.get(ExamAttempt,evaluation.attempt_id)
        completion=max(0,int(((attempt.submitted_at or attempt.server_end_at)-(attempt.started_at or attempt.submitted_at)).total_seconds()))
        rows.append((evaluation,attempt,(-D(evaluation.marks_obtained),evaluation.incorrect_questions,completion,attempt.submitted_at)))
    rows.sort(key=lambda row:row[2]); await db.execute(ResultRank.__table__.delete().where(ResultRank.exam_version_id==version.id))
    previous_key=None; previous_rank=0
    for position,(evaluation,attempt,key) in enumerate(rows,1):
        rank=previous_rank if key==previous_key else position
        db.add(ResultRank(exam_version_id=version.id,evaluation_id=evaluation.id,rank=rank,tie_break_snapshot={"score":str(evaluation.marks_obtained),"incorrect":evaluation.incorrect_questions,"completion_seconds":key[2],"submitted_at":attempt.submitted_at.isoformat() if attempt.submitted_at else None,"rule":version.ranking_rule or []}))
        previous_key,previous_rank=key,rank
    add_audit(db,"rank_generated","exam_version",version.public_id,actor,new_values={"ranked_attempts":len(rows),"rule":version.ranking_rule or []});await db.commit();return len(rows)

async def evaluation_detail(db: AsyncSession, evaluation: AttemptEvaluation, include_answers: bool):
    attempt=await db.get(ExamAttempt,evaluation.attempt_id);student=await db.get(User,attempt.student_user_id);profile=await db.scalar(select(StudentProfile).where(StudentProfile.user_id==student.id));version=await db.get(ExamVersion,attempt.exam_version_id);exam=await db.get(Exam,version.exam_id);rank=await db.scalar(select(ResultRank).where(ResultRank.evaluation_id==evaluation.id));scores=(await db.scalars(select(AttemptQuestionScore).where(AttemptQuestionScore.evaluation_id==evaluation.id))).all();sections=defaultdict(lambda:{"maximum_marks":Decimal("0"),"marks_obtained":Decimal("0"),"correct":0,"incorrect":0,"unanswered":0});analysis=defaultdict(lambda:{"maximum_marks":Decimal("0"),"marks_obtained":Decimal("0"),"correct":0,"attempted":0,"questions":0});question_rows=[]
    for score in scores:
        question=await db.get(AttemptQuestion,score.attempt_question_id);qversion=await db.get(QuestionVersion,question.question_version_id);section=await db.get(ExamSection,question.section_id) if question.section_id else None;key=section.title if section else "General";bucket=sections[key];bucket["maximum_marks"]+=D(score.maximum_marks);bucket["marks_obtained"]+=D(score.marks_awarded);bucket["correct"]+=score.answer_status==AnswerScoreStatus.CORRECT;bucket["incorrect"]+=score.answer_status==AnswerScoreStatus.INCORRECT;bucket["unanswered"]+=score.answer_status==AnswerScoreStatus.UNANSWERED
        snapshot=qversion.question_snapshot or {};subject=await db.get(Subject,snapshot.get("subject_id")) if snapshot.get("subject_id") else None;topic=await db.get(Topic,snapshot.get("topic_id")) if snapshot.get("topic_id") else None
        for dimension,label in [("subject",subject.name if subject else "Unclassified"),("topic",topic.name if topic else "Unclassified"),("difficulty",snapshot.get("difficulty_level","unclassified"))]:
            metric=analysis[(dimension,label)];metric["maximum_marks"]+=D(score.maximum_marks);metric["marks_obtained"]+=D(score.marks_awarded);metric["correct"]+=score.answer_status==AnswerScoreStatus.CORRECT;metric["attempted"]+=score.answer_status!=AnswerScoreStatus.UNANSWERED;metric["questions"]+=1
        if include_answers:
            option_text={item.get("public_id"):item.get("option_text") for item in (qversion.options_snapshot or [])}
            question_rows.append({"question":qversion.question_snapshot.get("question_text"),"response":[option_text.get(item,item) for item in score.response_snapshot],"correct_answer":[option_text.get(item,item) for item in score.correct_answer_snapshot],"answer_status":score.answer_status.value,"marks_awarded":str(score.marks_awarded),"maximum_marks":str(score.maximum_marks),"scoring_reason":score.scoring_reason,"explanation":qversion.question_snapshot.get("explanation")})
    section_rows=[{"section":name,**{k:(str(Q(v)) if isinstance(v,Decimal) else v) for k,v in values.items()},"percentage":str(Q(values["marks_obtained"]/values["maximum_marks"]*100 if values["maximum_marks"] else 0))} for name,values in sections.items()]
    analysis_rows=[{"dimension":dimension,"label":label,**{k:(str(Q(v)) if isinstance(v,Decimal) else v) for k,v in values.items()},"accuracy_rate":str(Q(values["correct"]/values["attempted"]*100 if values["attempted"] else 0)),"attempt_rate":str(Q(values["attempted"]/values["questions"]*100 if values["questions"] else 0))} for (dimension,label),values in analysis.items()]
    return {"evaluation_public_id":evaluation.public_id,"evaluation_version":evaluation.evaluation_version,"result_status":evaluation.status.value,"exam":{"public_id":exam.public_id,"title":exam.title,"code":exam.code},"candidate":{"public_id":student.public_id,"name":f"{student.first_name} {student.last_name}","student_code":profile.student_code if profile else None},"attempt":{"public_id":attempt.public_id,"number":attempt.attempt_number,"status":attempt.status.value,"started_at":attempt.started_at,"submitted_at":attempt.submitted_at,"completion_seconds":max(0,int(((attempt.submitted_at or attempt.server_end_at)-(attempt.started_at or attempt.submitted_at)).total_seconds()))},"score":{"total_marks":str(evaluation.total_marks),"marks_obtained":str(evaluation.marks_obtained),"negative_marks":str(evaluation.negative_marks),"percentage":str(evaluation.percentage),"pass_status":evaluation.pass_status,"correct":evaluation.correct_questions,"incorrect":evaluation.incorrect_questions,"partial":evaluation.partially_correct_questions,"unanswered":evaluation.unanswered_questions,"rank":rank.rank if rank else None},"sections":section_rows,"analysis":analysis_rows,"questions":question_rows}

async def exam_dashboard(db: AsyncSession, version: ExamVersion):
    assigned=await db.scalar(select(func.count(ExamAssignment.id)).where(ExamAssignment.exam_version_id==version.id)) or 0;attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==version.id))).all();submitted=[a for a in attempts if a.status in FINAL_ATTEMPTS];evaluations=[]
    for attempt in submitted:
        item=await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id==attempt.id).order_by(AttemptEvaluation.evaluation_version.desc()))
        if item:evaluations.append(item)
    scores=[float(e.marks_obtained) for e in evaluations];passed=sum(e.pass_status=="passed" for e in evaluations);publication=await db.scalar(select(ResultPublication).where(ResultPublication.exam_version_id==version.id,ResultPublication.is_active.is_(True)).order_by(ResultPublication.publication_version.desc()));section_totals=defaultdict(lambda:{"marks":Decimal("0"),"maximum":Decimal("0"),"candidates":0})
    for evaluation in evaluations:
        detail=await evaluation_detail(db,evaluation,False)
        for section in detail["sections"]:
            bucket=section_totals[section["section"]];bucket["marks"]+=D(section["marks_obtained"]);bucket["maximum"]+=D(section["maximum_marks"]);bucket["candidates"]+=1
    section_performance=[{"section":name,"average_marks":str(Q(values["marks"]/values["candidates"] if values["candidates"] else 0)),"average_percentage":str(Q(values["marks"]/values["maximum"]*100 if values["maximum"] else 0))} for name,values in section_totals.items()]
    return {"participation":{"assigned":assigned,"started":len(attempts),"submitted":len(submitted),"absent":max(0,assigned-len(attempts)),"auto_submitted":sum(a.status==AttemptStatus.AUTO_SUBMITTED for a in attempts),"passed":passed,"failed":len(evaluations)-passed},"performance":{"average_marks":Q(sum(scores)/len(scores) if scores else 0),"median_marks":Q(median(scores) if scores else 0),"highest_marks":Q(max(scores) if scores else 0),"lowest_marks":Q(min(scores) if scores else 0),"pass_percentage":Q(passed/len(evaluations)*100 if evaluations else 0),"average_completion_seconds":int(sum(max(0,((a.submitted_at or a.server_end_at)-(a.started_at or a.submitted_at)).total_seconds()) for a in submitted)/len(submitted)) if submitted else 0,"score_distribution":[{"label":f"{start}-{start+9}%","count":sum(start<=float(e.percentage)<start+10 for e in evaluations)} for start in range(0,100,10)],"section_performance":section_performance},"publication":{"status":"published" if publication else "unpublished","published_at":publication.published_at if publication else None,"mode":publication.publication_mode if publication else version.publication_mode}}
