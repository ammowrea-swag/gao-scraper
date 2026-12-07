<script>
  import { base } from '$app/paths';

  let reports = $state([]);
  let loading = $state(true);
  let error = $state('');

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

<main>
  <h1>GAO Report Tracker</h1>

  <p>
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
    <p>Showing {reports.length} reports.</p>
    <ul>
      {#each reports as report}
        <li>
          <a href={report.url} target="_blank" rel="noreferrer">{report.title || report.id}</a>
          {#if report.published_date}
            <span> — {report.published_date}</span>
          {/if}
          {#if report.doc_type}
            <span> ({report.doc_type})</span>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</main>
