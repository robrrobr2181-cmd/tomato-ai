-- Optional demo data. Run once after the other scripts. Create an API key for this team in the Admin Dashboard.
with t as (insert into public.teams(name,blocked_topics) values('Demo Support','{casino}') returning id),
p as (insert into public.prompts(team_id,name) select id,'support-reply' from t returning id,team_id),
v as (insert into public.prompt_versions select p.id,x.v,x.tpl from p,
  (values(1,'Answer the question: {{question}}'),(2,'Answer in one short sentence: {{question}}')) x(v,tpl)),
d as (insert into public.eval_datasets(team_id,name) select team_id,'basics' from p returning id)
insert into public.eval_cases(dataset_id,variables,expected)
 select d.id,x.v::jsonb,x.e from d,(values('{"question":"What is the capital of India?"}','Delhi'),('{"question":"What is 2+2?"}','4')) x(v,e);
