create table public.refund_orders(order_id text primary key, item text not null, amount_inr numeric not null,
 status text not null, delivered_at timestamptz, refunded boolean not null default false);
create table public.refund_cases(id uuid primary key default gen_random_uuid(), team_id uuid not null references public.teams on delete cascade,
 result jsonb not null, created_at timestamptz default now());
alter table public.refund_orders enable row level security;
alter table public.refund_cases enable row level security;
revoke all on public.refund_orders,public.refund_cases from anon,authenticated;
-- mock data: delivery ages are relative to the day you run this
insert into public.refund_orders values
 ('ORD-1001','Headphones',2499,'delivered',now()-interval '2 days',false),
 ('ORD-1002','Mixer',3999,'delivered',now()-interval '30 days',false),
 ('ORD-1003','Shoes',1799,'delivered',now()-interval '3 days',true),
 ('ORD-1004','Kettle',999,'in_transit',null,false);
