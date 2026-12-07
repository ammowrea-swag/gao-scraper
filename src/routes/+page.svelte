<script>
  import { base } from '$app/paths';

  let reports = $state([]);
  let loading = $state(true);
  let error = $state('');

  function formatDate(dateString) {
    if (!dateString) return 'Unknown date';
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateString);
    if (!match) return dateString;
    const [, year, month, day] = match;
    return `${month}-${day}-${year}`;
  }

  function requestingDepartment(report) {
    if (Array.isArray(report?.agency_tags) && report.agency_tags.length > 0) {
      return report.agency_tags[0];
    }
    if (Array.isArray(report?.topics) && report.topics.length > 0) {
      return report.topics[0];
    }
    return 'Department unavailable';
  }

  async function loadReports() {
    loading = true;
    error = '';

    try {
      const response = await fetch(`${base}/reports.json`);

      if (!response.ok) {
        throw new Error(`Could not load reports.json (${response.status})`);
      }

      const data = await response.json();
      reports = Array.isArray(data) ? data : [];
    } catch (err) {
      error = err instanceof Error ? err.message : 'Failed to load reports.';
      reports = [];
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    loadReports();
  });
</script>

<svelte:head>
  <title>GAO Report Tracker</title>
  <meta name="description" content="Latest GAO reports and testimonies scraped into reports.json." />
</svelte:head>

<main class="reports-page">
  <h1 class="headline">GAO Report Tracker</h1>

  <p class="subcopy">
    This page reads <strong>static/reports.json</strong>. To refresh data, run:
    <code>python3 gao_scraper.py</code>
  </p>

  {#if loading}
    <p>Loading reports…</p>
  {:else if error}
    <p>{error}</p>
  {:else if reports.length === 0}
    <p>No reports found yet. Run the scraper first.</p>
  {:else}
    <p class="report-count">Showing the {reports.length} most recent reports.</p>
    <ul class="report-list">
      {#each reports as report}
        <li>
          <span class="report-date"><p>Published: {formatDate(report.published_date)}</p></span>
          <a class="report-title" href={report.url} target="_blank" rel="noreferrer"
            >{report.title || report.id}</a
          >
          {#if report.id}
            <a
              class="report-id"
              href={report.pdf_url || report.url}
              target="_blank"
              rel="noreferrer"
            >
              GAO ID: {report.id}
            </a>
          {:else}
            <span class="report-id">GAO ID: Unavailable</span>
          {/if}
          <span class="report-department">{requestingDepartment(report)}</span>
        </li>
      {/each}
    </ul>
  {/if}
</main>
