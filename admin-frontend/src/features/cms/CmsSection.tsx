import { useState } from "react";
import { useAuth } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import PageHeader from "../../components/common/PageHeader";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import Tabs from "../../components/common/Tabs";
import { useUnsavedChanges } from "../../hooks/useUnsavedChanges";
import BlogTab from "./BlogTab";
import FaqTab from "./FaqTab";
import HomeSectionsTab from "./HomeSectionsTab";
import MediaTab from "./MediaTab";
import NavigationTab from "./NavigationTab";
import OverviewTab from "./OverviewTab";
import PagesTab from "./PagesTab";
import SiteSettingsTab from "./SiteSettingsTab";
import type { CmsTab } from "./websiteMap";
import { TAB_LABELS } from "./websiteMap";
import DesignManagedNote from "../../components/common/DesignManagedNote";
import { useDesignManaged } from "../../hooks/useDesignManaged";

const TAB_ORDER: CmsTab[] = ["overview", "home", "site", "pages", "faqs", "navigation", "blog", "media"];

function CmsSection() {
  // A store with a code template (the Ecommee team's design): its home and menu don't come from here.
  const managed = useDesignManaged();
  const { can } = useAuth();
  // On those stores the overview table, Homepage and Menus only point elsewhere (Store design): left out,
  // and the page opens on Logo & contact.
  const tabs = managed ? TAB_ORDER.filter((key) => !["overview", "home", "navigation"].includes(key)) : TAB_ORDER;
  const [chosen, setTab] = useState<CmsTab | null>(null);
  const tab = chosen && tabs.includes(chosen) ? chosen : tabs[0];
  const [siteDirty, setSiteDirty] = useState(false);
  const { requestLeave, pendingLeave, cancelLeave, discardLeave } = useUnsavedChanges(siteDirty, () => setSiteDirty(false));
  return (
    <>
      <PageHeader
        title="Website content"
        subtitle={`Change what customers see on your website — no developer needed. ${can(P.cmsPublish) ? "You can publish changes." : "You can prepare drafts; someone with publish rights makes them live."}`}
      />
      <Tabs
        active={tab}
        onChange={(next) => requestLeave(() => setTab(next))}
        tabs={tabs.map((key) => ({ key, label: TAB_LABELS[key] }))}
      />
      {tab === "overview" && <OverviewTab onOpen={setTab} />}
      {tab === "home" && (managed ? <DesignManagedNote what="Home page" /> : <HomeSectionsTab />)}
      {tab === "site" && <SiteSettingsTab onDirtyChange={setSiteDirty} />}
      {tab === "pages" && <PagesTab />}
      {tab === "faqs" && <FaqTab />}
      {tab === "navigation" && (managed ? <DesignManagedNote what="Menu" /> : <NavigationTab />)}
      {tab === "blog" && <BlogTab />}
      {tab === "media" && <MediaTab />}
      {pendingLeave && <ConfirmDialog title="Unsaved changes" message="You have unsaved changes. Do you want to discard them?" cancelLabel="Continue editing" confirmLabel="Discard changes" onCancel={cancelLeave} onConfirm={discardLeave} />}
    </>
  );
}

export default CmsSection;
