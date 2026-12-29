create function visible(e entries, viewer uuid) returns boolean stable language plpgsql as $$
begin
 if blocked(e.owner,viewer) or (e.expires is not null and e.expires<=now()) then return false; end if;
 if e.owner<>viewer and e.state<>'approved' then return false; end if;
 if e.parent is null then return true; end if;
 return exists(select from entries p where p.id=e.parent and p.state='approved' and visible(p,viewer)
 and (p.kind<>'group' or p.owner=viewer or exists(select from interactions where entry=p.id and kind='join' and owner=viewer)));
end $$;
