// React UI: read-only candlestick chart, live feed status, news and paper accuracy.
import React, {useEffect, useRef, useState} from 'react'; // React hooks.
import {createRoot} from 'react-dom/client'; // Mounts React app.
import {createChart} from 'lightweight-charts'; // TradingView Lightweight Charts v4 API.
import './style.css'; // Dark trading dashboard styling.
const API='http://localhost:8000'; // FastAPI URL when browser runs inside Ubuntu VM.
const NAMES={nifty:'NIFTY 50',sensex:'SENSEX',wti:'WTI / MCX (verify contract)',natural_gas:'Natural Gas (verify contract)'}; // Market labels.
function Chart({candles}) { // Candlestick chart component.
  const holder=useRef(null); // DOM element for chart.
  useEffect(()=>{ // Rebuilds chart when candle data changes.
    if(!holder.current||!candles.length)return; // Avoids rendering empty data.
    const chart=createChart(holder.current,{width:holder.current.clientWidth,height:380,layout:{background:{color:'#121c2d'},textColor:'#afc0d8'},grid:{vertLines:{color:'#26364d'},horzLines:{color:'#26364d'}},timeScale:{timeVisible:true}}); // Chart configuration.
    const series=chart.addCandlestickSeries({upColor:'#2bd2a4',downColor:'#fb6f82',wickUpColor:'#2bd2a4',wickDownColor:'#fb6f82',borderVisible:false}); // Candles.
    series.setData(candles); // Loads actual broker-collected OHLC data.
    chart.timeScale().fitContent(); // Fits available candles on screen.
    const resize=new ResizeObserver(()=>chart.applyOptions({width:holder.current?.clientWidth||500})); // Responsive sizing.
    resize.observe(holder.current); // Watches chart container.
    return ()=>{resize.disconnect();chart.remove()}; // Releases chart resources.
  },[candles]); // Updates only when candles change.
  return <div ref={holder} aria-label="Broker-collected candlestick chart"/>; // Chart placeholder.
}
function App(){ // Main dashboard component.
  const [asset,setAsset]=useState('nifty'); // Currently selected market.
  const [candles,setCandles]=useState([]); // Broker OHLC candles.
  const [status,setStatus]=useState(null); // Broker feed freshness.
  const [signals,setSignals]=useState([]); // Recent paper predictions.
  const [accuracy,setAccuracy]=useState(null); // Measured directional accuracy.
  const [news,setNews]=useState(null); // News-tone summary.
  const [error,setError]=useState(''); // API error message.
  const [updated,setUpdated]=useState(''); // Last UI refresh time.
  useEffect(()=>{ // Starts data refresh when market selection changes.
    let active=true; // Prevents state updates after unmount.
    async function refresh(){ // Retrieves all dashboard information.
      try{ // Handles temporary API/network failures.
        const paths=[`/api/candles/${asset}`,`/api/status/${asset}`,`/api/predictions/${asset}`,`/api/accuracy/${asset}`,`/api/news/${asset}`]; // Required endpoints.
        const responses=await Promise.all(paths.map(p=>fetch(API+p))); // Fetches in parallel.
        if(responses.some(r=>!r.ok))throw Error('Backend API unavailable'); // Validates responses.
        const [c,s,p,a,n]=await Promise.all(responses.map(r=>r.json())); // Parses JSON.
        if(!active)return; // Ignores stale response.
        setCandles(c);setStatus(s);setSignals(p);setAccuracy(a);setNews(n);setError('');setUpdated(new Date().toLocaleTimeString()); // Updates UI.
      }catch(e){if(active)setError(e.message)} // Shows failure without inventing values.
    }
    refresh(); // First refresh immediately.
    const timer=setInterval(refresh,5000); // Refreshes every 5 seconds.
    return ()=>{active=false;clearInterval(timer)}; // Stops timer when changing asset.
  },[asset]); // Runs on asset change.
  const last=signals[0]; // Most recent stored paper prediction.
  return <main className="shell"><header><div><h1>Market AI Paper Terminal</h1><p>Broker-collected data · Not an execution terminal</p></div><strong className="badge">PAPER ONLY</strong></header>
    <nav>{Object.entries(NAMES).map(([key,label])=><button type="button" key={key} className={key===asset?'active':''} onClick={()=>setAsset(key)}>{label}</button>)}</nav>
    {error&&<p role="alert" className="error">{error}</p>}
    <section className="grid"><div className="panel"><h2>{NAMES[asset]} · 15-minute candles</h2><p>Latest received price: <b>{status?.last_price??'No ticks'}</b> · Feed: <b>{status?.connected?'RECENT':'STALE / OFFLINE'}</b></p><p>Seconds since last received tick: {status?.seconds_since_received??'Unknown'} · Reported event age: {status?.reported_age_ms??'Unknown'} ms</p>{candles.length?<Chart candles={candles}/>:<p>No broker candles collected yet.</p>}</div>
    <aside className="panel"><h2>AI Paper Decision</h2><div className="signal">{last?.signal??'NO PREDICTION'}</div><dl><dt>Reference close</dt><dd>{last?.price??'—'}</dd><dt>ML upward score</dt><dd>{last?.score!=null?(last.score*100).toFixed(1)+'% (uncalibrated)':'—'}</dd><dt>News headlines</dt><dd>{news?.headline_count??0}</dd><dt>Headline tone</dt><dd>{news?.sentiment??'Unavailable'}</dd><dt>Evaluated predictions</dt><dd>{accuracy?.evaluated??0}</dd><dt>Correct predictions</dt><dd>{accuracy?.correct??0}</dd><dt>Directional accuracy</dt><dd>{accuracy?.accuracy!=null?(accuracy.accuracy*100).toFixed(1)+'%':'Not measured'}</dd></dl><p>News tone is context only. ML predicts next-candle direction, not target-hit probability.</p></aside></section>
    <section className="panel"><h2>Paper Prediction History</h2>{signals.length?<div className="scroll"><table><thead><tr><th>Candle</th><th>Signal</th><th>Score</th><th>Reference price</th><th>Outcome</th></tr></thead><tbody>{signals.map((s,i)=><tr key={i}><td>{new Date(s.time).toLocaleString()}</td><td>{s.signal}</td><td>{s.score.toFixed(3)}</td><td>{s.price}</td><td>{!s.resolved?'Pending':s.signal==='WAIT'?'Abstained':s.correct?'Correct':'Incorrect'}</td></tr>)}</tbody></table></div>:<p>No predictions yet. Collect broker candles, train a model, then start the paper monitor.</p>}</section><footer>Last UI update: {updated||'Not connected'} · No broker orders, P&L or guaranteed prediction accuracy.</footer></main>;
}
createRoot(document.getElementById('root')).render(<App/>); // Starts React.
