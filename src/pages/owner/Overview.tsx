import { StatCard, PageHeader, EmptyState } from "@/components/dashboard/StatCard";
import { Star, MessageSquare, AlertCircle, CheckCircle2, Bot, Clock, MapPin, ThumbsUp, Inbox } from "lucide-react";

export default function Overview() {
  return (
    <>
      <PageHeader title="Business Overview" subtitle="Real-time reputation metrics and review processing." />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Reviews" value="0" icon={Star} />
        <StatCard label="Average Rating" value="0.0" icon={ThumbsUp} />
        <StatCard label="Pending Replies" value="0" icon={Clock} />
        <StatCard label="Negative Reviews" value="0" icon={AlertCircle} />
        <StatCard label="Replies Posted" value="0" icon={CheckCircle2} />
        <StatCard label="Auto-Replies" value="0" icon={Bot} />
        <StatCard label="WhatsApp Pending" value="0" icon={MessageSquare} />
        <StatCard label="Locations" value="0" icon={MapPin} />
      </div>

      <div className="grid lg:grid-cols-2 gap-4 mt-6">
        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Reviews & Replies</h3>
          <EmptyState
            icon={Star}
            title="No reviews yet"
            message="Connect your Google Business Profile to begin syncing and replying to customer reviews."
          />
        </div>

        <div className="card-soft p-6">
          <h3 className="font-serif text-xl mb-4">Rating distribution</h3>
          <EmptyState
            icon={ThumbsUp}
            title="No ratings data"
            message="Rating breakdowns will show here once reviews are imported."
          />
        </div>
      </div>

      <div className="card-soft p-6 mt-6">
        <h3 className="font-serif text-xl mb-4">Recent activity</h3>
        <EmptyState
          icon={Inbox}
          title="No activity recorded"
          message="Review events, AI drafts, and WhatsApp approval notices will stream here in real time."
        />
      </div>
    </>
  );
}
