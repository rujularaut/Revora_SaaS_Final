import { useState } from "react";
import { PageHeader } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { mockTemplates } from "@/lib/mock-data";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Plus, Copy, Trash2, Edit3 } from "lucide-react";

const categories = ["All", "5-star happy customer", "4-star positive review", "Neutral review", "1–2 star complaint", "Delayed service complaint", "Staff behavior complaint", "Food quality complaint", "Clinic appointment complaint", "Salon service complaint", "Gym trainer complaint", "No-text rating-only review"];

export default function Templates() {
  const [open, setOpen] = useState(false);
  const [cat, setCat] = useState("All");
  const list = cat === "All" ? mockTemplates : mockTemplates.filter(t => t.category === cat);
  return (
    <>
      <PageHeader title="Templates" subtitle="Reusable response building blocks for every scenario."
        actions={<button onClick={() => setOpen(true)} className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-medium inline-flex items-center gap-2"><Plus className="size-3.5" /> Create template</button>} />

      <div className="card-soft p-3 flex gap-2 overflow-x-auto mb-4">
        {categories.map(c => (
          <button key={c} onClick={() => setCat(c)} className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium ${cat === c ? "bg-primary text-primary-foreground" : "hover:bg-secondary text-muted-foreground"}`}>{c}</button>
        ))}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {list.map(t => (
          <div key={t.id} className="card-soft p-5">
            <div className="flex justify-between items-start mb-3">
              <h3 className="font-serif text-lg leading-tight">{t.name}</h3>
              <StatusBadge tone={t.active ? "active" : "cancelled"}>{t.active ? "Active" : "Off"}</StatusBadge>
            </div>
            <div className="text-xs text-muted-foreground space-y-1">
              <div>Category · {t.category}</div>
              <div>Tone · {t.tone}</div>
              <div>Used · {t.uses} times</div>
            </div>
            <div className="mt-4 flex gap-1">
              <button className="p-2 hover:bg-secondary rounded-md text-muted-foreground"><Edit3 className="size-4" /></button>
              <button className="p-2 hover:bg-secondary rounded-md text-muted-foreground"><Copy className="size-4" /></button>
              <button className="p-2 hover:bg-secondary rounded-md text-destructive"><Trash2 className="size-4" /></button>
            </div>
          </div>
        ))}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader><DialogTitle className="font-serif text-2xl">Create template</DialogTitle></DialogHeader>
          <div className="space-y-4">
            <Field label="Template name" placeholder="Five-star Thanks" />
            <div className="grid grid-cols-2 gap-3">
              <SelectField label="Category" options={categories.slice(1)} />
              <SelectField label="Tone" options={["Warm", "Casual", "Formal", "Friendly", "Apologetic"]} />
            </div>
            <div>
              <label className="text-sm font-medium">Template text</label>
              <textarea rows={4} defaultValue="Thank you so much, {{customer_name}}! We're delighted to hear about your experience at {{business_name}}." className="mt-1.5 w-full rounded-lg border border-input bg-background p-3 text-sm" />
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                {["{{customer_name}}", "{{business_name}}", "{{location_name}}", "{{service_name}}"].map(v => (
                  <code key={v} className="px-2 py-1 rounded bg-secondary text-foreground/80">{v}</code>
                ))}
              </div>
            </div>
            <button className="w-full rounded-full bg-primary text-primary-foreground py-2.5 font-medium">Save template</button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
function Field({ label, ...rest }: any) {
  return <div><label className="text-sm font-medium">{label}</label><input {...rest} className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm" /></div>;
}
function SelectField({ label, options }: { label: string; options: string[] }) {
  return <div><label className="text-sm font-medium">{label}</label><select className="mt-1.5 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm">{options.map(o => <option key={o}>{o}</option>)}</select></div>;
}
